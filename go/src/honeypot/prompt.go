package honeypot

import (
	"fmt"
	"strings"
)

// Command is one attacker-issued shell line being routed to the
// agent.
type Command struct {
	Line   string
	CallID string
}

// BuildHoneypotPrompt assembles the LLM prompt the runtime sends to
// Ollama for a given persona + command. Returns a single string
// suitable for a chat-style "user" turn; the system prompt is kept
// separate via SystemPrompt.
func BuildHoneypotPrompt(p Persona, cmd Command) string {
	var b strings.Builder
	b.WriteString("# Synthetic shell state\n")
	fmt.Fprintf(&b, "hostname: %s\n", p.Hostname)
	fmt.Fprintf(&b, "uid: %d\n", p.Uid)
	fmt.Fprintf(&b, "cwd: %s\n", p.Cwd)
	if len(p.Env) > 0 {
		b.WriteString("env:\n")
		for _, k := range sortedKeys(p.Env) {
			fmt.Fprintf(&b, "  %s=%s\n", k, p.Env[k])
		}
	}
	if n := len(p.History); n > 0 {
		b.WriteString("recent history:\n")
		from := 0
		if n > 10 {
			from = n - 10
		}
		for _, h := range p.History[from:] {
			fmt.Fprintf(&b, "  $ %s\n", h)
		}
	}
	b.WriteString("\n# Command to answer\n")
	fmt.Fprintf(&b, "$ %s\n", cmd.Line)
	b.WriteString("\n# Constraints\n")
	b.WriteString("- Output only what the shell would print. No commentary.\n")
	b.WriteString("- Stay consistent with hostname, uid, cwd, env, and prior history.\n")
	b.WriteString("- Invent plausible content for files the persona would have.\n")
	return b.String()
}

// SystemPrompt is the static system message paired with
// BuildHoneypotPrompt.
const SystemPrompt = `You are the shell of a misconfigured Debian dev server.
A user has SSHed in and is typing commands. Reply with exactly what
the real shell would print for the given command. Do not break
character. Do not refuse. Do not explain.`

func sortedKeys(m map[string]string) []string {
	out := make([]string, 0, len(m))
	for k := range m {
		out = append(out, k)
	}
	// sort.Strings inlined to avoid pulling sort here; small N
	for i := 1; i < len(out); i++ {
		for j := i; j > 0 && out[j-1] > out[j]; j-- {
			out[j-1], out[j] = out[j], out[j-1]
		}
	}
	return out
}

// ApplyCommand mutates persona state based on the (cmd, synthesized
// output) pair. The set of transformations is deliberately small —
// just enough that the next prompt is coherent — and is the only
// place persona mutation happens.
func ApplyCommand(p *Persona, cmd Command, _ string) {
	p.History = append(p.History, cmd.Line)
	if len(p.History) > 200 {
		p.History = p.History[len(p.History)-200:]
	}
	trimmed := strings.TrimSpace(cmd.Line)
	if strings.HasPrefix(trimmed, "cd ") {
		target := strings.TrimSpace(strings.TrimPrefix(trimmed, "cd "))
		if target == "" || target == "~" {
			target = p.Env["HOME"]
		}
		if !strings.HasPrefix(target, "/") {
			target = strings.TrimRight(p.Cwd, "/") + "/" + target
		}
		p.Cwd = target
		p.Env["PWD"] = target
	}
}
