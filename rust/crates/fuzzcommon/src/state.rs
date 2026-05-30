//! Persistent campaign state.

use crate::{Bitmap, Candidate, Corpus, CrashSet};
use serde::{Deserialize, Serialize};

/// "Binary map" — what `analyze_binary` produces. PROMPT §5.
/// Real implementation uses `object` + `goblin`. The stub picks out a few
/// fixed strings so tests can assert against deterministic content.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BinaryMap {
    pub path: String,
    pub byte_size: u64,
    pub interesting_symbols: Vec<String>,
}

impl BinaryMap {
    /// Stand-in for symbol-table parsing. Returns a deterministic set of
    /// plausible symbols based on the file size so tests are stable.
    pub fn analyze_stub(path: &str, bytes: &[u8]) -> Self {
        let mut interesting = vec![
            "decode_array_len".to_string(),
            "decode_map_len".to_string(),
            "read_u32_le".to_string(),
            "validate_magic".to_string(),
        ];
        if bytes.len() > 4096 {
            interesting.push("recurse_value".into());
        }
        Self {
            path: path.into(),
            byte_size: bytes.len() as u64,
            interesting_symbols: interesting,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FuzzState {
    pub bitmap: Bitmap,
    pub corpus: Corpus,
    pub crashes: CrashSet,
    pub recent_findings: Vec<String>,
    pub strategy_rounds: u64,
}

impl FuzzState {
    pub fn seed_from(map: &BinaryMap, seed_corpus_dir: &str) -> Self {
        // PROMPT §5: "seed_from" produces an initial corpus from a stub
        // binary analysis. Real impl walks `seed_corpus_dir`; the stub just
        // synthesises one seed per interesting symbol so the agent has
        // something to mutate from on first iteration.
        let mut corpus = Corpus::default();
        for (i, sym) in map.interesting_symbols.iter().enumerate() {
            corpus.add(Candidate::new(
                format!("seed:{i}:{sym}").into_bytes(),
                format!("symbol-seed:{sym}"),
            ));
        }
        if corpus.is_empty() {
            // Fall back to an empty input so the first loop iteration runs.
            corpus.add(Candidate::new(vec![], "empty"));
        }
        // Folder hint just stored for traceability.
        let _ = seed_corpus_dir;

        Self {
            bitmap: Bitmap::with_capacity(64 * 1024),
            corpus,
            crashes: CrashSet::default(),
            recent_findings: vec![],
            strategy_rounds: 0,
        }
    }

    pub fn into_report(self) -> crate::FuzzReport {
        crate::FuzzReport {
            edges_covered: self.bitmap.popcount(),
            corpus_size: self.corpus.len(),
            unique_crashes: self.crashes.unique(),
            stop_reason: "budget_exhausted".into(),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn seed_from_produces_initial_corpus() {
        let map = BinaryMap::analyze_stub("/work/target", b"hello world");
        let state = FuzzState::seed_from(&map, "/work/seed_corpus");
        assert!(!state.corpus.is_empty(), "corpus should not be empty after seed");
        assert_eq!(state.corpus.len(), map.interesting_symbols.len());
        // Each seed encodes the symbol it was derived from.
        for (cand, sym) in state.corpus.items.iter().zip(map.interesting_symbols.iter()) {
            assert!(String::from_utf8_lossy(&cand.bytes).contains(sym));
        }
    }

    #[test]
    fn analyze_stub_is_stable() {
        let a = BinaryMap::analyze_stub("/p", b"abcd");
        let b = BinaryMap::analyze_stub("/p", b"abcd");
        assert_eq!(a.interesting_symbols, b.interesting_symbols);
    }
}
