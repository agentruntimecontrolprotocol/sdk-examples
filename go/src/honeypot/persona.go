// Package honeypot implements the persona-state, prompt-building, and
// inspection primitives the SSH honeypot demo uses on top of the ARCP
// runtime. Everything in here is pure Go with no ARCP imports so it
// can be exercised by a fast smoke test.
package honeypot

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"sync"
	"time"
)

// FakeFile is one synthetic file in the persona's fake filesystem.
type FakeFile struct {
	Content string    `json:"content"`
	Mode    string    `json:"mode,omitempty"`
	MTime   time.Time `json:"mtime"`
}

// ArtifactRef is a recorded artefact the attacker dropped into the
// session (e.g. an scp-uploaded ELF).
type ArtifactRef struct {
	URI         string `json:"uri"`
	ContentType string `json:"content_type"`
	ByteSize    uint64 `json:"byte_size"`
	SHA256      string `json:"sha256"`
}

// Persona is the per-job synthetic-shell state. Persisted across
// resumes by the runtime so a reconnecting attacker sees the same
// home dir, the same history, the same uid.
type Persona struct {
	Hostname    string              `json:"hostname"`
	Uid         int                 `json:"uid"`
	Cwd         string              `json:"cwd"`
	Env         map[string]string   `json:"env"`
	FakeFS      map[string]FakeFile `json:"fake_fs"`
	History     []string            `json:"history"`
	LastSeen    time.Time           `json:"last_seen"`
	DroppedBins []ArtifactRef       `json:"dropped_bins,omitempty"`
}

// NewPersona returns a freshly-seeded persona with the canonical
// "misconfigured Debian dev box" defaults.
func NewPersona(hostname string) Persona {
	if hostname == "" {
		hostname = "debian-prod-04"
	}
	return Persona{
		Hostname: hostname,
		Uid:      1001,
		Cwd:      "/home/ubuntu",
		Env: map[string]string{
			"USER":  "ubuntu",
			"HOME":  "/home/ubuntu",
			"PATH":  "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
			"SHELL": "/bin/bash",
			"PWD":   "/home/ubuntu",
			"TERM":  "xterm-256color",
		},
		FakeFS: map[string]FakeFile{
			"/etc/hostname": {
				Content: hostname + "\n",
				MTime:   time.Unix(1700000000, 0).UTC(),
			},
		},
		History:  []string{},
		LastSeen: time.Now().UTC(),
	}
}

// Store is a tiny JSON-on-disk persona store. One file per job id,
// atomic via temp-file + rename. Plenty for a demo; production swaps
// it for Postgres or Bolt.
type Store struct {
	dir string
	mu  sync.Mutex
}

// OpenStore returns a Store rooted at dir, creating the directory if
// needed.
func OpenStore(dir string) (*Store, error) {
	if dir == "" {
		dir = "/data"
	}
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return nil, fmt.Errorf("honeypot store: mkdir: %w", err)
	}
	return &Store{dir: dir}, nil
}

func (s *Store) path(key string) string {
	return filepath.Join(s.dir, sanitize(key)+".json")
}

// Load returns the persona for key, or ok=false if absent.
func (s *Store) Load(key string) (Persona, bool, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	body, err := os.ReadFile(s.path(key))
	if err != nil {
		if os.IsNotExist(err) {
			return Persona{}, false, nil
		}
		return Persona{}, false, err
	}
	var p Persona
	if err := json.Unmarshal(body, &p); err != nil {
		return Persona{}, false, err
	}
	return p, true, nil
}

// Save atomically writes the persona under key.
func (s *Store) Save(key string, p Persona) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	body, err := json.MarshalIndent(p, "", "  ")
	if err != nil {
		return err
	}
	full := s.path(key)
	tmp := full + ".tmp"
	if err := os.WriteFile(tmp, body, 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, full)
}

// LoadOrCreate returns the existing persona for key or seeds and
// persists a new one with the supplied hostname.
func (s *Store) LoadOrCreate(key, hostname string) (Persona, error) {
	p, ok, err := s.Load(key)
	if err != nil {
		return Persona{}, err
	}
	if ok {
		return p, nil
	}
	p = NewPersona(hostname)
	if err := s.Save(key, p); err != nil {
		return Persona{}, err
	}
	return p, nil
}

// Keys enumerates every persisted persona key. Used by the smoke test
// and could be used by an admin tool.
func (s *Store) Keys() ([]string, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	entries, err := os.ReadDir(s.dir)
	if err != nil {
		return nil, err
	}
	out := make([]string, 0, len(entries))
	for _, e := range entries {
		if e.IsDir() {
			continue
		}
		name := e.Name()
		if filepath.Ext(name) != ".json" {
			continue
		}
		out = append(out, name[:len(name)-len(".json")])
	}
	sort.Strings(out)
	return out, nil
}

// sanitize keeps the key filesystem-safe.
func sanitize(key string) string {
	out := make([]rune, 0, len(key))
	for _, r := range key {
		switch {
		case r >= '0' && r <= '9', r >= 'a' && r <= 'z', r >= 'A' && r <= 'Z',
			r == '-', r == '_', r == '.':
			out = append(out, r)
		default:
			out = append(out, '_')
		}
	}
	if len(out) == 0 {
		return "_"
	}
	if len(out) > 96 {
		out = out[:96]
	}
	return string(out)
}
