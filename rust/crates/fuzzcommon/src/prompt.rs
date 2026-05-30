//! Strategy-prompt builder. PROMPT §5: the model is asked for an array of
//! byte-sequence candidates plus reasoning. We feed it the symbol summary
//! and the most recent findings so it can adapt.

use crate::{BinaryMap, Persona};
use std::fmt::Write as _;

#[derive(Debug, Clone, Default)]
pub struct CoverageSummary {
    pub edges_covered: u32,
    pub edges_total: u32,
    pub corpus_size: usize,
    pub unique_crashes: usize,
}

pub fn build_strategy_prompt(
    map: &BinaryMap,
    recent_findings: &[String],
    cov: &CoverageSummary,
    persona: Persona,
) -> String {
    let mut s = String::with_capacity(1024);
    let _ = writeln!(s, "You are a coverage-guided fuzzing strategist.");
    let _ = writeln!(s, "Persona: {:?} — {}", persona, persona.description());
    let _ = writeln!(s);
    let _ = writeln!(s, "## Target binary summary");
    let _ = writeln!(s, "path: {}", map.path);
    let _ = writeln!(s, "byte_size: {}", map.byte_size);
    let _ = writeln!(s, "interesting symbols:");
    for sym in map.interesting_symbols.iter().take(20) {
        let _ = writeln!(s, "  - {}", sym);
    }
    let _ = writeln!(s);
    let _ = writeln!(s, "## Coverage state");
    let _ = writeln!(
        s,
        "edges: {}/{}  corpus: {}  unique_crashes: {}",
        cov.edges_covered, cov.edges_total, cov.corpus_size, cov.unique_crashes,
    );
    let _ = writeln!(s);
    let _ = writeln!(s, "## Recent findings");
    if recent_findings.is_empty() {
        let _ = writeln!(s, "  (none — campaign just started)");
    } else {
        for f in recent_findings.iter().rev().take(8) {
            let _ = writeln!(s, "  - {}", f);
        }
    }
    let _ = writeln!(s);
    let _ = writeln!(s, "Reply as JSON matching the registered schema. Provide up to 20 candidates.");
    s
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::state::BinaryMap;

    #[test]
    fn prompt_includes_recent_findings() {
        let map = BinaryMap {
            path: "/work/target".into(),
            byte_size: 1024,
            interesting_symbols: vec!["decode_array_len".into(), "decode_map_len".into()],
        };
        let findings = vec![
            "length=0xFFFFFFFF crashed at decode_array_len".to_string(),
            "depth>=6 unlocked +12 edges".to_string(),
        ];
        let cov = CoverageSummary { edges_covered: 42, edges_total: 1024, corpus_size: 7, unique_crashes: 1 };
        let s = build_strategy_prompt(&map, &findings, &cov, Persona::LengthConfusionHunter);
        assert!(s.contains("decode_array_len"));
        assert!(s.contains("depth>=6 unlocked"));
        assert!(s.contains("LengthConfusionHunter"));
        assert!(s.contains("42/1024"));
    }
}
