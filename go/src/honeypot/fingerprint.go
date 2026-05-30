package honeypot

import (
	"crypto/sha256"
	"encoding/hex"
	"strings"
)

// SSHVersion is a parsed SSH protocol banner.
//
//	SSH-<protoversion>-<softwareversion> [SP comment]
//
// The empty SSHVersion is returned when the banner does not parse.
type SSHVersion struct {
	Proto    string // e.g. "2.0"
	Software string // e.g. "OpenSSH_8.4p1"
	Comment  string // e.g. "Debian-5"
	Raw      string
}

// ParseSSHVersion extracts the components from an SSH identification
// string. The argument is the banner exchanged on TCP open, exactly as
// described in RFC 4253 §4.2.
func ParseSSHVersion(line string) SSHVersion {
	line = strings.TrimRight(line, "\r\n")
	out := SSHVersion{Raw: line}
	if !strings.HasPrefix(line, "SSH-") {
		return out
	}
	rest := line[len("SSH-"):]
	// proto ends at next '-'
	dash := strings.IndexByte(rest, '-')
	if dash < 0 {
		return out
	}
	out.Proto = rest[:dash]
	tail := rest[dash+1:]
	if sp := strings.IndexByte(tail, ' '); sp >= 0 {
		out.Software = tail[:sp]
		out.Comment = tail[sp+1:]
	} else {
		out.Software = tail
	}
	return out
}

// SessionFingerprint deterministically hashes the (remote_addr,
// client_version, pubkey-fingerprint-or-empty) tuple into a 32-hex
// identifier suitable for use as the persona-store key and the ARCP
// idempotency key. Reconnects from the same source with the same
// client version land on the same persona.
func SessionFingerprint(remoteAddr, clientVersion, pubkeyFP string) string {
	host := remoteAddr
	if i := strings.LastIndexByte(remoteAddr, ':'); i > 0 {
		host = remoteAddr[:i]
	}
	h := sha256.New()
	h.Write([]byte(host))
	h.Write([]byte{0})
	h.Write([]byte(clientVersion))
	h.Write([]byte{0})
	h.Write([]byte(pubkeyFP))
	return hex.EncodeToString(h.Sum(nil))[:32]
}
