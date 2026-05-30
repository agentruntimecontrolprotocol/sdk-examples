package honeypot

import "testing"

func TestDetectDroppedBinaryScpELF(t *testing.T) {
	// scp wire control line followed by ELF header.
	body := []byte("C0755 16 mirai\n\x7fELF\x02\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00")
	got := DetectDroppedBinary(string(body), "")
	if got == nil {
		t.Fatal("expected drop, got nil")
	}
	if got.ContentType != "application/x-elf" {
		t.Errorf("ContentType: %q", got.ContentType)
	}
	if len(got.Bytes) < 4 || string(got.Bytes[:4]) != "\x7fELF" {
		t.Errorf("bytes did not retain ELF magic, got %q", got.Bytes[:min(8, len(got.Bytes))])
	}
	if len(got.SHA256) != 64 {
		t.Errorf("sha256 length: %d", len(got.SHA256))
	}
}

func TestDetectDroppedBinaryRejectsPlainText(t *testing.T) {
	got := DetectDroppedBinary("ls /home", "uid=1001\nfile.txt\n")
	if got != nil {
		t.Errorf("expected nil for plain command, got %+v", got)
	}
}

func TestDetectDroppedBinaryHeredocELF(t *testing.T) {
	body := "cat <<EOF > /tmp/x\n\x7fELF padding"
	got := DetectDroppedBinary(body, "")
	if got == nil {
		t.Fatal("expected heredoc drop, got nil")
	}
	if got.ContentType != "application/x-elf" {
		t.Errorf("ContentType: %q", got.ContentType)
	}
}

func min(a, b int) int {
	if a < b {
		return a
	}
	return b
}
