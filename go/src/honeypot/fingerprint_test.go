package honeypot

import "testing"

func TestParseSSHVersion(t *testing.T) {
	cases := []struct {
		in       string
		proto    string
		software string
		comment  string
	}{
		{"SSH-2.0-OpenSSH_8.4p1 Debian-5", "2.0", "OpenSSH_8.4p1", "Debian-5"},
		{"SSH-2.0-libssh_0.10.5\r\n", "2.0", "libssh_0.10.5", ""},
		{"SSH-1.99-OldSSH", "1.99", "OldSSH", ""},
	}
	for _, c := range cases {
		got := ParseSSHVersion(c.in)
		if got.Proto != c.proto || got.Software != c.software || got.Comment != c.comment {
			t.Errorf("ParseSSHVersion(%q) = %+v, want proto=%q software=%q comment=%q",
				c.in, got, c.proto, c.software, c.comment)
		}
	}

	// Malformed: returns Raw but empty Proto.
	bad := ParseSSHVersion("HTTP/1.1 200 OK")
	if bad.Proto != "" || bad.Raw != "HTTP/1.1 200 OK" {
		t.Errorf("bad parse: %+v", bad)
	}
}

func TestSessionFingerprintStableAndPortIgnored(t *testing.T) {
	a := SessionFingerprint("10.0.0.1:54321", "SSH-2.0-OpenSSH_8.4p1", "")
	b := SessionFingerprint("10.0.0.1:9999", "SSH-2.0-OpenSSH_8.4p1", "")
	if a != b {
		t.Errorf("port should not affect fingerprint: %s vs %s", a, b)
	}
	if len(a) != 32 {
		t.Errorf("fingerprint length: %d", len(a))
	}

	c := SessionFingerprint("10.0.0.2:54321", "SSH-2.0-OpenSSH_8.4p1", "")
	if a == c {
		t.Error("different remote should change fingerprint")
	}
}
