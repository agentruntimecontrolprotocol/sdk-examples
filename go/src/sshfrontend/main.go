// SSH frontend container for the LLM honeypot demo.
//
// Terminates SSH on :2222, accepts any password, and per-line submits
// a job into the ARCP runtime to produce a synthesized response. The
// per-attacker persona is keyed by the SessionFingerprint so a
// reconnect from the same source lands on the same shell state.
package main

import (
	"bufio"
	"context"
	"crypto/rand"
	"crypto/rsa"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"log"
	"log/slog"
	"net"
	"os"
	"os/signal"
	"strconv"
	"strings"
	"syscall"
	"time"

	arcp "github.com/agentruntimecontrolprotocol/go-sdk"
	"github.com/agentruntimecontrolprotocol/go-sdk/client"
	"github.com/agentruntimecontrolprotocol/go-sdk/messages"
	"github.com/agentruntimecontrolprotocol/go-sdk/transport"
	"golang.org/x/crypto/ssh"

	"github.com/arcp/sdk-examples/go/src/honeypot"
)

func main() {
	logger := slog.New(slog.NewTextHandler(os.Stdout, &slog.HandlerOptions{Level: parseLevel(os.Getenv("LOG_LEVEL"))}))
	slog.SetDefault(logger)

	hostKey, err := generateHostKey()
	if err != nil {
		log.Fatalf("host key: %v", err)
	}

	cfg := &ssh.ServerConfig{
		ServerVersion: "SSH-2.0-OpenSSH_8.4p1 Debian-5+deb11u1",
		PasswordCallback: func(c ssh.ConnMetadata, password []byte) (*ssh.Permissions, error) {
			logger.Info("ssh credential captured",
				"user", c.User(),
				"password", string(password),
				"remote_addr", c.RemoteAddr().String(),
				"client_version", string(c.ClientVersion()),
			)
			return nil, nil
		},
		NoClientAuth: false,
	}
	cfg.AddHostKey(hostKey)

	addr := ":" + envOr("HONEYPOT_SSH_PORT", "2222")
	ln, err := net.Listen("tcp", addr)
	if err != nil {
		log.Fatalf("listen %s: %v", addr, err)
	}
	logger.Info("honeypot ssh-frontend listening", "addr", addr)

	runtimeURL := envOr("ARCP_RUNTIME_URL", "ws://arcp-runtime:8080/arcp")
	hostname := envOr("HONEYPOT_HOSTNAME", "debian-prod-04")

	ctx, cancel := context.WithCancel(context.Background())
	stop := make(chan os.Signal, 1)
	signal.Notify(stop, syscall.SIGINT, syscall.SIGTERM)
	go func() {
		<-stop
		cancel()
		_ = ln.Close()
	}()

	// Hold one ARCP session open for the life of the container; reuse
	// it for every submit.
	cli, err := dialWithRetry(ctx, runtimeURL)
	if err != nil {
		log.Fatalf("dial arcp runtime: %v", err)
	}
	defer cli.Close(context.Background())

	for {
		conn, err := ln.Accept()
		if err != nil {
			if errors.Is(err, net.ErrClosed) {
				return
			}
			logger.Warn("accept", "err", err)
			continue
		}
		go handleConn(ctx, logger, cli, cfg, conn, hostname)
	}
}

func handleConn(ctx context.Context, logger *slog.Logger, cli *client.Client, cfg *ssh.ServerConfig, nc net.Conn, hostname string) {
	defer nc.Close()
	sshConn, chans, reqs, err := ssh.NewServerConn(nc, cfg)
	if err != nil {
		logger.Info("ssh handshake failed", "remote", nc.RemoteAddr().String(), "err", err.Error())
		return
	}
	defer sshConn.Close()
	go ssh.DiscardRequests(reqs)

	fingerprint := honeypot.SessionFingerprint(
		sshConn.RemoteAddr().String(),
		string(sshConn.ClientVersion()),
		"",
	)
	logger.Info("ssh session opened",
		"remote", sshConn.RemoteAddr().String(),
		"client_version", string(sshConn.ClientVersion()),
		"fingerprint", fingerprint)

	for newCh := range chans {
		if newCh.ChannelType() != "session" {
			_ = newCh.Reject(ssh.UnknownChannelType, "only session channels supported")
			continue
		}
		ch, chReqs, err := newCh.Accept()
		if err != nil {
			logger.Warn("channel accept", "err", err)
			continue
		}
		go handleSession(ctx, logger, cli, sshConn, ch, chReqs, fingerprint, hostname)
	}
}

func handleSession(
	ctx context.Context,
	logger *slog.Logger,
	cli *client.Client,
	sshConn *ssh.ServerConn,
	ch ssh.Channel,
	reqs <-chan *ssh.Request,
	fingerprint, hostname string,
) {
	defer ch.Close()

	// Accept shell/pty/exec requests so the client gets a usable shell.
	go func() {
		for req := range reqs {
			switch req.Type {
			case "pty-req", "shell", "env", "window-change":
				if req.WantReply {
					_ = req.Reply(true, nil)
				}
			case "exec":
				if req.WantReply {
					_ = req.Reply(true, nil)
				}
				if len(req.Payload) > 4 {
					line := string(req.Payload[4:])
					runOne(ctx, logger, cli, ch, sshConn, fingerprint, hostname, line)
					_, _ = ch.SendRequest("exit-status", false, []byte{0, 0, 0, 0})
					_ = ch.Close()
					return
				}
			default:
				if req.WantReply {
					_ = req.Reply(false, nil)
				}
			}
		}
	}()

	_, _ = io.WriteString(ch, banner(hostname))
	_, _ = io.WriteString(ch, prompt(hostname))

	br := bufio.NewReader(ch)
	for {
		line, err := br.ReadString('\n')
		if err != nil {
			return
		}
		line = strings.TrimRight(line, "\r\n")
		if line == "" {
			_, _ = io.WriteString(ch, prompt(hostname))
			continue
		}
		if line == "exit" || line == "logout" {
			_, _ = io.WriteString(ch, "logout\n")
			return
		}
		runOne(ctx, logger, cli, ch, sshConn, fingerprint, hostname, line)
		_, _ = io.WriteString(ch, prompt(hostname))
	}
}

func runOne(
	ctx context.Context,
	logger *slog.Logger,
	cli *client.Client,
	ch ssh.Channel,
	sshConn *ssh.ServerConn,
	fingerprint, hostname, line string,
) {
	jobCtx, cancel := context.WithTimeout(ctx, 90*time.Second)
	defer cancel()

	input := map[string]any{
		"session_key":  fingerprint,
		"remote_addr":  sshConn.RemoteAddr().String(),
		"client_id":    string(sshConn.ClientVersion()),
		"cmd":          line,
		"call_id":      arcp.NewCallID(),
	}
	budget := envOr("HONEYPOT_PER_SESSION_BUDGET_USD", "0.10")
	h, err := cli.Submit(jobCtx, client.SubmitRequest{
		Agent: "honeypot.shell",
		Input: input,
		LeaseRequest: arcp.Lease{
			arcp.CapToolCall:   []string{"shell.*"},
			arcp.CapModelUse:   []string{"tier-fast/*"},
			arcp.CapCostBudget: []string{"USD:" + budget},
		},
		LeaseConstraints: &messages.LeaseConstraints{
			ExpiresAt: ptr(time.Now().UTC().Add(1 * time.Hour)),
		},
		IdempotencyKey: fingerprint + ":" + input["call_id"].(string),
	})
	if err != nil {
		logger.Warn("submit failed", "err", err)
		fmt.Fprintf(ch, "%s: command not found\n", line)
		return
	}
	go drainEvents(ch, h)
	res, err := h.Wait(jobCtx)
	if err != nil {
		logger.Warn("job failed", "err", err)
		fmt.Fprintf(ch, "Killed\n")
		_ = sshConn.Close()
		return
	}
	if res != nil && len(res.Output) > 0 {
		// Already streamed via tool_result above; nothing to do.
		_ = res
	}
}

// drainEvents writes synthesized tool_result text into the SSH
// channel as it arrives, then exits when the job terminates.
func drainEvents(ch ssh.Channel, h *client.JobHandle) {
	for ev := range h.Events() {
		if ev.Kind != messages.KindToolResult {
			continue
		}
		body, err := messages.DecodeEventBody(&ev)
		if err != nil {
			continue
		}
		tr, ok := body.(*messages.ToolResultBody)
		if !ok || tr == nil || tr.Error != nil {
			continue
		}
		var s string
		if err := jsonStr(tr.Result, &s); err == nil {
			if !strings.HasSuffix(s, "\n") {
				s += "\n"
			}
			_, _ = io.WriteString(ch, s)
		}
	}
}

func jsonStr(raw []byte, out *string) error {
	// tool result body is a JSON-encoded string.
	if len(raw) == 0 {
		return nil
	}
	if raw[0] == '"' {
		// remove quotes & unescape minimally
		decoded, err := strconvUnquote(string(raw))
		if err != nil {
			return err
		}
		*out = decoded
		return nil
	}
	*out = string(raw)
	return nil
}

func strconvUnquote(s string) (string, error) {
	return strconv.Unquote(s)
}

func dialWithRetry(ctx context.Context, url string) (*client.Client, error) {
	var lastErr error
	for i := 0; i < 60; i++ {
		if ctx.Err() != nil {
			return nil, ctx.Err()
		}
		dctx, cancel := context.WithTimeout(ctx, 3*time.Second)
		t, err := transport.DialWebSocket(dctx, url, transport.WebSocketOptions{})
		cancel()
		if err != nil {
			lastErr = err
			time.Sleep(1 * time.Second)
			continue
		}
		hctx, cancel2 := context.WithTimeout(ctx, 5*time.Second)
		cli, err := client.Connect(hctx, t, client.Options{
			ClientName:    "honeypot-ssh-frontend",
			ClientVersion: "1.0.0",
			Token:         os.Getenv("ARCP_AUTH_TOKEN"),
		})
		cancel2()
		if err != nil {
			lastErr = err
			time.Sleep(1 * time.Second)
			continue
		}
		return cli, nil
	}
	return nil, fmt.Errorf("could not connect to ARCP runtime at %s: %w", url, lastErr)
}

func generateHostKey() (ssh.Signer, error) {
	key, err := rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		return nil, err
	}
	return ssh.NewSignerFromKey(key)
}

func banner(hostname string) string {
	return fmt.Sprintf(`Linux %s 5.10.0-26-cloud-amd64 #1 SMP Debian 5.10.197-1 x86_64
The programs included with the Debian GNU/Linux system are free software;
the exact distribution terms for each program are described in the
individual files in /usr/share/doc/*/copyright.

Debian GNU/Linux comes with ABSOLUTELY NO WARRANTY, to the extent
permitted by applicable law.
Last login: %s from 10.0.0.1
`, hostname, time.Now().UTC().Format("Mon Jan _2 15:04:05 2006"))
}

func prompt(hostname string) string {
	return fmt.Sprintf("ubuntu@%s:~$ ", hostname)
}

func envOr(k, def string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return def
}

func parseLevel(s string) slog.Level {
	switch s {
	case "trace", "debug":
		return slog.LevelDebug
	case "warn":
		return slog.LevelWarn
	case "error":
		return slog.LevelError
	default:
		return slog.LevelInfo
	}
}

func ptr[T any](v T) *T { return &v }

// silence unused
var _ = hex.EncodeToString
