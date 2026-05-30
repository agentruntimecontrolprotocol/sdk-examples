package honeypot

import (
	"crypto/sha256"
	"encoding/hex"
	"strings"
)

// DroppedBinary describes a binary payload the attacker pushed into
// the synthetic shell (e.g. via scp or a base64-piped heredoc). Bytes
// is the raw payload; ContentType is a best-effort guess.
type DroppedBinary struct {
	Bytes       []byte
	ContentType string
	SHA256      string
}

// ELF magic is "\x7fELF". Detection rule: command looks like a binary
// transfer AND the carried payload begins with an ELF header.
//
// The two transfer paths we recognise:
//
//   - scp-style: command starts with "C<mode> <size> <name>\n"
//     followed by the raw bytes (this is the scp wire protocol).
//   - paste-style: a heredoc whose body decodes as binary; we look at
//     the post-newline tail.
//
// Both reduce to "find the body, check the magic". The function
// returns nil when no drop is detected.
func DetectDroppedBinary(cmdLine string, _ string) *DroppedBinary {
	if len(cmdLine) == 0 {
		return nil
	}
	body := extractBody(cmdLine)
	if len(body) < 4 {
		return nil
	}
	if !isELF(body) {
		return nil
	}
	sum := sha256.Sum256(body)
	return &DroppedBinary{
		Bytes:       body,
		ContentType: "application/x-elf",
		SHA256:      hex.EncodeToString(sum[:]),
	}
}

func extractBody(cmdLine string) []byte {
	// scp wire format: "C0755 1234 mirai\n<bytes...>"
	if strings.HasPrefix(cmdLine, "C0") || strings.HasPrefix(cmdLine, "C1") {
		if idx := strings.IndexByte(cmdLine, '\n'); idx >= 0 && idx+1 < len(cmdLine) {
			return []byte(cmdLine[idx+1:])
		}
	}
	// Heredoc / piped paste: take everything after the first newline.
	if idx := strings.IndexByte(cmdLine, '\n'); idx >= 0 && idx+1 < len(cmdLine) {
		return []byte(cmdLine[idx+1:])
	}
	return []byte(cmdLine)
}

func isELF(b []byte) bool {
	return len(b) >= 4 && b[0] == 0x7f && b[1] == 'E' && b[2] == 'L' && b[3] == 'F'
}
