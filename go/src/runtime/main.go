// Runtime container for the LLM honeypot demo.
//
// Registers a single agent (honeypot.shell) that the SSH frontend
// submits one job per attacker command into. The agent loads (or
// creates) a per-session persona from the on-disk store, runs the
// command through Ollama, emits ARCP events for tool_call →
// tool_result, cost.inference, progress, log, and (on detected
// drops) artifact_ref, then persists the mutated persona before
// returning.
package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"syscall"
	"time"

	arcp "github.com/agentruntimecontrolprotocol/go-sdk"
	"github.com/agentruntimecontrolprotocol/go-sdk/middleware/nethttp"
	"github.com/agentruntimecontrolprotocol/go-sdk/server"

	"github.com/arcp/sdk-examples/go/src/honeypot"
)

// agentInput is the per-job input payload submitted by the SSH
// frontend. One job per attacker-typed line.
type agentInput struct {
	SessionKey string `json:"session_key"`
	RemoteAddr string `json:"remote_addr"`
	ClientID   string `json:"client_id"`
	Cmd        string `json:"cmd"`
	CallID     string `json:"call_id"`
}

func main() {
	logger := slog.New(slog.NewTextHandler(os.Stdout, &slog.HandlerOptions{Level: parseLevel(os.Getenv("LOG_LEVEL"))}))
	slog.SetDefault(logger)

	storeDir := envOr("RUNTIME_STORE_DIR", "/data")
	store, err := honeypot.OpenStore(storeDir)
	if err != nil {
		log.Fatalf("persona store: %v", err)
	}

	hostnameDefault := envOr("HONEYPOT_HOSTNAME", "debian-prod-04")
	ollama := honeypot.NewOllamaClient(os.Getenv("OLLAMA_URL"), os.Getenv("OLLAMA_MODEL"))

	srv := server.New(server.Options{
		Name:    "honeypot-runtime",
		Version: "1.0.0",
	})

	srv.RegisterAgent("honeypot.shell", func(ctx context.Context, input json.RawMessage, jc *server.JobContext) (any, error) {
		var in agentInput
		if err := json.Unmarshal(input, &in); err != nil {
			return nil, arcp.ErrInvalidRequest.WithMessage("bad input: " + err.Error())
		}
		if in.SessionKey == "" {
			return nil, arcp.ErrInvalidRequest.WithMessage("session_key required")
		}
		if in.CallID == "" {
			in.CallID = arcp.NewCallID()
		}

		persona, err := store.LoadOrCreate(in.SessionKey, hostnameDefault)
		if err != nil {
			return nil, fmt.Errorf("load persona: %w", err)
		}

		jc.Log(slog.LevelInfo, "honeypot.shell command received",
			slog.String("remote_addr", in.RemoteAddr),
			slog.String("client_id", in.ClientID))

		cmd := honeypot.Command{Line: in.Cmd, CallID: in.CallID}
		jc.Thought("planning response for: " + in.Cmd)

		// Emit the tool_call so subscribers see the command verbatim.
		_ = jc.ToolCall("shell.execute", map[string]any{
			"cmd": in.Cmd,
			"cwd": persona.Cwd,
		})

		prompt := honeypot.BuildHoneypotPrompt(persona, cmd)

		maxTokens := atoiOr(os.Getenv("HONEYPOT_MAX_TOKENS"), 256)
		out, usage, err := ollama.Chat(ctx, honeypot.SystemPrompt, prompt, maxTokens)
		if err != nil {
			jc.ToolError(in.CallID, fmt.Errorf("inference failed: %w", err))
			return nil, err
		}

		// Emit cost.inference; SDK debits the lease budget when the
		// metric name is prefixed with "cost." and the unit matches a
		// budgeted currency.
		jc.Metric("cost.inference", usage.USD, "USD", map[string]string{
			"model": ollama.Model,
		})

		honeypot.ApplyCommand(&persona, cmd, out)
		persona.LastSeen = time.Now().UTC()
		if drop := honeypot.DetectDroppedBinary(in.Cmd, out); drop != nil {
			ref := honeypot.ArtifactRef{
				URI:         "arcp-blob://" + drop.SHA256,
				ContentType: drop.ContentType,
				ByteSize:    uint64(len(drop.Bytes)),
				SHA256:      drop.SHA256,
			}
			persona.DroppedBins = append(persona.DroppedBins, ref)
			jc.ArtifactRef(ref.URI, ref.ContentType, ref.ByteSize, ref.SHA256)
		}
		if err := store.Save(in.SessionKey, persona); err != nil {
			jc.Log(slog.LevelWarn, "persona save failed", slog.String("err", err.Error()))
		}

		jc.ToolResult(in.CallID, out)
		jc.Progress(uint64(len(persona.History)), 0, "commands", "")

		return map[string]any{
			"output":         out,
			"prompt_tokens":  usage.PromptTokens,
			"output_tokens":  usage.OutputTokens,
			"cost_usd":       usage.USD,
			"history_length": len(persona.History),
		}, nil
	})

	host := envOr("ARCP_RUNTIME_HOST", "0.0.0.0")
	port := envOr("ARCP_RUNTIME_PORT", "8080")
	path := envOr("ARCP_RUNTIME_PATH", "/arcp")
	addr := host + ":" + port

	mux := http.NewServeMux()
	mux.Handle(path, nethttp.NewHandler(srv, nethttp.Options{
		Path:         path,
		AllowedHosts: []string{"localhost", "127.0.0.1", "[::1]", "arcp-runtime", "0.0.0.0"},
	}))
	mux.HandleFunc("/healthz", func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte("ok"))
	})

	httpSrv := &http.Server{Addr: addr, Handler: mux}
	go func() {
		logger.Info("honeypot runtime listening", "addr", addr, "path", path)
		if err := httpSrv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			log.Fatalf("listen: %v", err)
		}
	}()

	stop := make(chan os.Signal, 1)
	signal.Notify(stop, syscall.SIGINT, syscall.SIGTERM)
	<-stop
	shutCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = httpSrv.Shutdown(shutCtx)
	_ = srv.Close()
}

func envOr(k, def string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return def
}

func atoiOr(s string, def int) int {
	if v, err := strconv.Atoi(s); err == nil && v > 0 {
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
