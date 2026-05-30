package honeypot

import (
	"strings"
	"testing"
)

func TestBuildHoneypotPromptStructure(t *testing.T) {
	p := NewPersona("debian-prod-04")
	p.History = []string{"whoami", "id"}
	out := BuildHoneypotPrompt(p, Command{Line: "ls /home", CallID: "c1"})

	for _, want := range []string{
		"hostname: debian-prod-04",
		"uid: 1001",
		"cwd: /home/ubuntu",
		"USER=ubuntu",
		"$ whoami",
		"$ id",
		"$ ls /home",
		"Output only what the shell would print",
	} {
		if !strings.Contains(out, want) {
			t.Errorf("prompt missing %q\n--- prompt ---\n%s", want, out)
		}
	}
}

func TestApplyCommandUpdatesCwdAndHistory(t *testing.T) {
	p := NewPersona("")
	ApplyCommand(&p, Command{Line: "cd /tmp"}, "")
	if p.Cwd != "/tmp" {
		t.Errorf("cwd after cd /tmp: %q", p.Cwd)
	}
	if p.Env["PWD"] != "/tmp" {
		t.Errorf("PWD env after cd: %q", p.Env["PWD"])
	}
	if len(p.History) != 1 || p.History[0] != "cd /tmp" {
		t.Errorf("history: %v", p.History)
	}

	// Relative cd: appended to current cwd.
	ApplyCommand(&p, Command{Line: "cd sub"}, "")
	if p.Cwd != "/tmp/sub" {
		t.Errorf("cwd after relative cd: %q", p.Cwd)
	}

	// History is capped.
	for i := 0; i < 300; i++ {
		ApplyCommand(&p, Command{Line: "x"}, "")
	}
	if len(p.History) > 200 {
		t.Errorf("history exceeded cap: %d", len(p.History))
	}
}
