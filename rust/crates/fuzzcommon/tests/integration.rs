//! Cross-module integration tests for fuzzcommon.

use fuzzcommon::prompt::{build_strategy_prompt, CoverageSummary};
use fuzzcommon::{
    derive_idempotency_key, Bitmap, BinaryMap, CrashSet, FuzzState, Persona, StrategyPlan,
};

#[test]
fn end_to_end_seed_then_absorb_then_report() {
    let map = BinaryMap::analyze_stub("/work/target", &vec![0u8; 8192]);
    let mut state = FuzzState::seed_from(&map, "/work/seed_corpus");
    assert!(!state.corpus.is_empty());

    let delta = Bitmap::from_bytes({
        let mut v = vec![0u8; 128];
        v[0] = 0xFF;
        v
    });
    let new = state.bitmap.absorb(&delta).expect("new edges seen");
    assert_eq!(new, 8);

    let report = state.into_report();
    assert_eq!(report.edges_covered, 8);
    assert!(report.corpus_size > 0);
}

#[test]
fn prompt_round_trips_findings_and_coverage() {
    let map = BinaryMap::analyze_stub("/work/target", &[0u8; 256]);
    let findings = vec!["depth 6 → crash".to_string()];
    let cov = CoverageSummary { edges_covered: 99, edges_total: 1024, corpus_size: 4, unique_crashes: 1 };
    let p = build_strategy_prompt(&map, &findings, &cov, Persona::DepthBomber);
    assert!(p.contains("depth 6"));
    assert!(p.contains("DepthBomber"));
    assert!(p.contains("99/1024"));
}

#[test]
fn idempotency_key_round_trips() {
    let k = derive_idempotency_key(b"\xC0\x01\x00\x00\x00\x00");
    assert!(k.starts_with("fuzz:"));
    let k2 = derive_idempotency_key(b"\xC0\x01\x00\x00\x00\x00");
    assert_eq!(k, k2);
}

#[test]
fn strategy_plan_parses_model_response() {
    use base64::Engine;
    let b64 = base64::engine::general_purpose::STANDARD.encode(b"\xC0\x01\xFF\xFF\xFF\xFF");
    let json = format!(r#"{{"reasoning":"length confusion at array head","candidates":[{{"bytes_b64":"{b64}","rationale":"oversize len"}}]}}"#);
    let plan: StrategyPlan = serde_json::from_str(&json).unwrap();
    use rand::SeedableRng;
    let mut rng = rand::rngs::StdRng::from_seed([0u8; 32]);
    let cands = plan.candidates(&mut rng);
    assert_eq!(cands.len(), 1);
    assert_eq!(cands[0].bytes, b"\xC0\x01\xFF\xFF\xFF\xFF");
}

#[test]
fn crash_dedup_uses_canonical_stack_hash() {
    let mut set = CrashSet::default();
    let stderr_a = "thread 'main' panicked at examples/target_cbor/src/lib.rs:103:25:\nindex out of bounds: the len is 5 but the index is 6";
    let stderr_b = "thread 'main' panicked at examples/target_cbor/src/lib.rs:107:33:\nindex out of bounds: the len is 9 but the index is 12";
    assert!(set.record("arcp-blob://a", stderr_a));
    assert!(!set.record("arcp-blob://b", stderr_b), "different inputs hitting same site → same class");
    assert_eq!(set.unique(), 1);
}
