// Defender dashboard for the LLM honeypot demo.
//
// Opens an ARCP session, polls session.list_jobs for honeypot.shell
// jobs, subscribes to each, and renders a live split-pane TUI of
// per-attacker activity. Artifacts referenced by artifact_ref events
// are written to ./loot/<job_id>/.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"log"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"

	arcp "github.com/agentruntimecontrolprotocol/go-sdk"
	"github.com/agentruntimecontrolprotocol/go-sdk/client"
	"github.com/agentruntimecontrolprotocol/go-sdk/messages"
	"github.com/agentruntimecontrolprotocol/go-sdk/transport"

	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
)

type session struct {
	jobID   string
	agent   string
	status  string
	remote  string
	cmds    int
	usd     float64
	events  []string
	updated time.Time
}

type model struct {
	mu          sync.Mutex
	sessions    map[string]*session
	order       []string
	selected    int
	width       int
	height      int
	connected   bool
	lootDir     string
	statusLine  string
}

type tickMsg time.Time

type eventMsg struct {
	jobID string
	ev    messages.JobEvent
	agent string
	addr  string
}

type listMsg struct {
	jobs []messages.JobInfo
}

func main() {
	lootDir := envOr("HONEYPOT_DROP_DIR", "./loot")
	_ = os.MkdirAll(lootDir, 0o755)

	m := &model{
		sessions: map[string]*session{},
		lootDir:  lootDir,
	}

	url := envOr("ARCP_RUNTIME_URL", "ws://arcp-runtime:8080/arcp")
	bg := context.Background()

	cli, err := dial(bg, url)
	if err != nil {
		log.Fatalf("dial: %v", err)
	}
	defer cli.Close(bg)
	m.connected = true

	p := tea.NewProgram(m, tea.WithAltScreen())

	go pollLoop(bg, cli, p)

	if _, err := p.Run(); err != nil {
		fmt.Println("tui:", err)
	}
}

func pollLoop(ctx context.Context, cli *client.Client, p *tea.Program) {
	known := map[string]*client.Subscription{}
	t := time.NewTicker(2 * time.Second)
	defer t.Stop()
	for {
		select {
		case <-ctx.Done():
			return
		case <-t.C:
			list, err := cli.ListJobs(ctx, client.ListJobsRequest{
				Filter: messages.ListJobsFilter{
					Agent:  "honeypot.shell",
					Status: []string{messages.StatusRunning, messages.StatusPending},
				},
				Limit: 200,
			})
			if err != nil {
				continue
			}
			p.Send(listMsg{jobs: list.Jobs})
			for _, info := range list.Jobs {
				if _, ok := known[info.JobID]; ok {
					continue
				}
				sub, err := cli.Subscribe(ctx, info.JobID, client.SubscribeOptions{History: true})
				if err != nil {
					continue
				}
				known[info.JobID] = sub
				go forwardSub(p, info, sub)
			}
		}
	}
}

func forwardSub(p *tea.Program, info messages.JobInfo, sub *client.Subscription) {
	for ev := range sub.Events() {
		p.Send(eventMsg{
			jobID: info.JobID,
			ev:    ev,
			agent: info.Agent,
		})
	}
}

func (m *model) Init() tea.Cmd {
	return tea.Tick(time.Second, func(t time.Time) tea.Msg { return tickMsg(t) })
}

func (m *model) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {
	case tea.WindowSizeMsg:
		m.width = msg.Width
		m.height = msg.Height
		return m, nil
	case tea.KeyMsg:
		switch msg.String() {
		case "ctrl+c", "q":
			return m, tea.Quit
		case "up", "k":
			if m.selected > 0 {
				m.selected--
			}
		case "down", "j":
			if m.selected < len(m.order)-1 {
				m.selected++
			}
		}
	case tickMsg:
		return m, tea.Tick(time.Second, func(t time.Time) tea.Msg { return tickMsg(t) })
	case listMsg:
		m.applyList(msg.jobs)
		return m, nil
	case eventMsg:
		m.applyEvent(msg)
		return m, nil
	}
	return m, nil
}

func (m *model) applyList(jobs []messages.JobInfo) {
	m.mu.Lock()
	defer m.mu.Unlock()
	for _, j := range jobs {
		s, ok := m.sessions[j.JobID]
		if !ok {
			s = &session{jobID: j.JobID, agent: j.Agent, status: j.Status}
			m.sessions[j.JobID] = s
			m.order = append(m.order, j.JobID)
		}
		s.status = j.Status
	}
	sort.Strings(m.order)
}

func (m *model) applyEvent(em eventMsg) {
	m.mu.Lock()
	defer m.mu.Unlock()
	s, ok := m.sessions[em.jobID]
	if !ok {
		s = &session{jobID: em.jobID, agent: em.agent, status: messages.StatusRunning}
		m.sessions[em.jobID] = s
		m.order = append(m.order, em.jobID)
		sort.Strings(m.order)
	}
	s.updated = time.Now()

	body, err := messages.DecodeEventBody(&em.ev)
	if err != nil {
		return
	}
	switch em.ev.Kind {
	case messages.KindToolCall:
		if b, ok := body.(*messages.ToolCallBody); ok {
			var args map[string]any
			_ = json.Unmarshal(b.Args, &args)
			cmd, _ := args["cmd"].(string)
			s.cmds++
			s.events = appendCap(s.events, fmt.Sprintf("$ %s", cmd), 200)
		}
	case messages.KindToolResult:
		if b, ok := body.(*messages.ToolResultBody); ok && b.Error == nil {
			var out string
			_ = json.Unmarshal(b.Result, &out)
			lines := strings.Split(strings.TrimRight(out, "\n"), "\n")
			for _, ln := range lines {
				s.events = appendCap(s.events, "  "+ln, 200)
			}
		}
	case messages.KindMetric:
		if b, ok := body.(*messages.MetricBody); ok && b.Name == "cost.inference" {
			s.usd += b.Value
		}
	case messages.KindArtifactRef:
		if b, ok := body.(*messages.ArtifactRefBody); ok {
			s.events = appendCap(s.events, fmt.Sprintf("[ARTIFACT] %s (%d bytes, %s)", b.URI, b.ByteSize, b.SHA256), 200)
			// Persist a stub-record indicating the artefact existed.
			dir := filepath.Join(m.lootDir, em.jobID)
			_ = os.MkdirAll(dir, 0o755)
			_ = os.WriteFile(filepath.Join(dir, b.SHA256+".meta"),
				[]byte(fmt.Sprintf("uri=%s\ncontent_type=%s\nbyte_size=%d\n", b.URI, b.ContentType, b.ByteSize)),
				0o644)
		}
	case messages.KindThought:
		if b, ok := body.(*messages.ThoughtBody); ok {
			s.events = appendCap(s.events, "[think] "+b.Text, 200)
		}
	case messages.KindLog:
		if b, ok := body.(*messages.LogBody); ok {
			s.events = appendCap(s.events, "[log] "+b.Message, 200)
		}
	}
}

func appendCap(xs []string, x string, cap int) []string {
	xs = append(xs, x)
	if len(xs) > cap {
		xs = xs[len(xs)-cap:]
	}
	return xs
}

var (
	titleStyle = lipgloss.NewStyle().Bold(true).Foreground(lipgloss.Color("205"))
	dimStyle   = lipgloss.NewStyle().Foreground(lipgloss.Color("241"))
	hiStyle    = lipgloss.NewStyle().Foreground(lipgloss.Color("82"))
)

func (m *model) View() string {
	m.mu.Lock()
	defer m.mu.Unlock()
	title := titleStyle.Render("ARCP honeypot dashboard")
	if !m.connected {
		return title + "\n\nconnecting to runtime..."
	}
	left := []string{title, dimStyle.Render(fmt.Sprintf("sessions: %d   (q to quit, j/k to navigate)", len(m.order))), ""}
	for i, id := range m.order {
		s := m.sessions[id]
		marker := "  "
		if i == m.selected {
			marker = "> "
		}
		left = append(left, fmt.Sprintf("%s%s  %s  cmds=%d  $%.4f  %s", marker, short(id), s.status, s.cmds, s.usd, s.remote))
	}
	right := []string{titleStyle.Render("event stream"), ""}
	if len(m.order) > 0 && m.selected < len(m.order) {
		sel := m.sessions[m.order[m.selected]]
		if sel != nil {
			right = append(right, hiStyle.Render(short(sel.jobID)))
			right = append(right, sel.events...)
		}
	} else {
		right = append(right, dimStyle.Render("waiting for an attacker..."))
	}
	leftBlock := strings.Join(left, "\n")
	rightBlock := strings.Join(right, "\n")
	return lipgloss.JoinHorizontal(lipgloss.Top,
		lipgloss.NewStyle().Width(40).Render(leftBlock),
		lipgloss.NewStyle().Render(rightBlock),
	)
}

func short(id string) string {
	if len(id) > 12 {
		return id[:12]
	}
	return id
}

func dial(ctx context.Context, url string) (*client.Client, error) {
	for i := 0; i < 60; i++ {
		dctx, cancel := context.WithTimeout(ctx, 3*time.Second)
		t, err := transport.DialWebSocket(dctx, url, transport.WebSocketOptions{})
		cancel()
		if err == nil {
			cli, err := client.Connect(ctx, t, client.Options{
				ClientName:    "honeypot-dashboard",
				ClientVersion: "1.0.0",
				Token:         os.Getenv("ARCP_AUTH_TOKEN"),
			})
			if err == nil {
				return cli, nil
			}
		}
		time.Sleep(time.Second)
	}
	return nil, fmt.Errorf("could not connect to %s", url)
}

func envOr(k, def string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return def
}

// silence unused on minimal builds
var _ = arcp.ProtocolVersion
