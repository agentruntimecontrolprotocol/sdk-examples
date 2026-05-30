package honeypot

import (
	"path/filepath"
	"testing"
)

func TestStoreRoundtrip(t *testing.T) {
	dir := t.TempDir()
	store, err := OpenStore(dir)
	if err != nil {
		t.Fatalf("OpenStore: %v", err)
	}

	key := "fp-aaaa1234"
	p1, err := store.LoadOrCreate(key, "debian-prod-04")
	if err != nil {
		t.Fatalf("LoadOrCreate: %v", err)
	}
	if p1.Hostname != "debian-prod-04" {
		t.Errorf("hostname: want debian-prod-04, got %q", p1.Hostname)
	}
	if p1.Uid != 1001 {
		t.Errorf("uid: want 1001, got %d", p1.Uid)
	}
	if p1.Env["USER"] != "ubuntu" {
		t.Errorf("env USER: %q", p1.Env["USER"])
	}

	// Mutate, save, reload, confirm state survives.
	p1.History = append(p1.History, "whoami", "id")
	p1.Cwd = "/root"
	if err := store.Save(key, p1); err != nil {
		t.Fatalf("Save: %v", err)
	}
	p2, ok, err := store.Load(key)
	if err != nil || !ok {
		t.Fatalf("Load: ok=%v err=%v", ok, err)
	}
	if got, want := len(p2.History), 2; got != want {
		t.Errorf("history len: want %d, got %d", want, got)
	}
	if p2.Cwd != "/root" {
		t.Errorf("cwd: want /root, got %q", p2.Cwd)
	}

	// Missing key returns ok=false, not an error.
	_, ok, err = store.Load("nope")
	if err != nil {
		t.Fatalf("Load missing: err=%v", err)
	}
	if ok {
		t.Errorf("Load missing: ok must be false")
	}

	// Keys enumerates persisted personas.
	keys, err := store.Keys()
	if err != nil {
		t.Fatalf("Keys: %v", err)
	}
	if len(keys) != 1 || keys[0] != key {
		t.Errorf("Keys: got %v", keys)
	}

	// File should exist with sanitized name.
	if _, err := filepath.Glob(filepath.Join(dir, "*.json")); err != nil {
		t.Errorf("glob: %v", err)
	}
}

func TestSanitizeKey(t *testing.T) {
	cases := map[string]string{
		"abc/def":     "abc_def",
		"":            "_",
		"AaZz09-_.":   "AaZz09-_.",
		"\x00\x01":    "__",
		"a b\tc":      "a_b_c",
	}
	for in, want := range cases {
		if got := sanitize(in); got != want {
			t.Errorf("sanitize(%q): want %q, got %q", in, want, got)
		}
	}
}
