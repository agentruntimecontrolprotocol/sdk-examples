//! Crash dedup. A "stack hash" canonicalises a crash class — multiple inputs
//! that reach the same panic site are recorded only once.
//!
//! The real implementation would parse `stderr_tail` for the libFuzzer /
//! `RUST_BACKTRACE` frames. The stub canonicalises by taking the first
//! `panicked at ...` line (stripped of column/line numbers) and hashing it.

use serde::{Deserialize, Serialize};
use sha2::Digest;
use std::collections::HashMap;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CrashRecord {
    pub stack_hash: String,
    pub example_blob_uri: String,
    pub stderr_excerpt: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct CrashSet {
    by_hash: HashMap<String, CrashRecord>,
}

impl CrashSet {
    /// Returns true if this crash class is new.
    pub fn record(&mut self, blob_uri: &str, stderr_tail: &str) -> bool {
        let hash = canonical_stack_hash(stderr_tail);
        if self.by_hash.contains_key(&hash) {
            return false;
        }
        self.by_hash.insert(
            hash.clone(),
            CrashRecord {
                stack_hash: hash,
                example_blob_uri: blob_uri.into(),
                stderr_excerpt: stderr_tail.chars().take(512).collect(),
            },
        );
        true
    }

    pub fn unique(&self) -> usize {
        self.by_hash.len()
    }

    pub fn records(&self) -> impl Iterator<Item = &CrashRecord> {
        self.by_hash.values()
    }
}

/// Canonicalise a stack trace by stripping `:line:col` suffixes and hashing
/// the first panic frame.
pub fn canonical_stack_hash(stderr: &str) -> String {
    let frame = stderr
        .lines()
        .find(|l| l.contains("panicked at") || l.contains("thread '") || l.contains("note: run with"))
        .unwrap_or("");
    // Strip ":<digits>" sequences so `foo.rs:42:7` and `foo.rs:43:1` hash the
    // same. This is a deliberately blunt canonicalisation; a real
    // implementation would walk the whole backtrace.
    let mut cleaned = String::with_capacity(frame.len());
    let mut chars = frame.chars().peekable();
    while let Some(c) = chars.next() {
        if c == ':' && chars.peek().is_some_and(|n| n.is_ascii_digit()) {
            while chars.peek().is_some_and(|n| n.is_ascii_digit() || *n == ':') {
                chars.next();
            }
        } else {
            cleaned.push(c);
        }
    }
    let mut h = sha2::Sha256::new();
    h.update(cleaned.as_bytes());
    hex::encode(h.finalize())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dedup_by_canonical_hash() {
        let mut set = CrashSet::default();
        let a = "thread 'main' panicked at src/lib.rs:42:7:\nindex out of bounds";
        let b = "thread 'main' panicked at src/lib.rs:43:1:\nindex out of bounds";
        let c = "thread 'main' panicked at other.rs:1:1:\nunwrap on None";
        assert!(set.record("arcp-blob://a", a));
        assert!(!set.record("arcp-blob://b", b), "same site → dedup'd");
        assert!(set.record("arcp-blob://c", c));
        assert_eq!(set.unique(), 2);
    }

    #[test]
    fn canonical_hash_is_stable_across_line_numbers() {
        let h1 = canonical_stack_hash("thread 'main' panicked at foo.rs:10:5:\noops");
        let h2 = canonical_stack_hash("thread 'main' panicked at foo.rs:999:99:\noops");
        assert_eq!(h1, h2);
    }
}
