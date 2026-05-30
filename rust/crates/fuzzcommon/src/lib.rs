//! Shared types for the ARCP coverage-guided fuzzer example.
//!
//! Kept dependency-light so the unit tests run in milliseconds without
//! tokio runtimes, docker, or network.

pub mod bitmap;
pub mod corpus;
pub mod crashes;
pub mod job;
pub mod persona;
pub mod prompt;
pub mod state;
pub mod strategy;

pub use bitmap::Bitmap;
pub use corpus::{Candidate, Corpus};
pub use crashes::CrashSet;
pub use job::{FuzzJob, FuzzReport, RunArgs, RunResult};
pub use persona::Persona;
pub use state::{BinaryMap, FuzzState};
pub use strategy::{StrategyPlan, STRATEGY_SCHEMA};

/// Derive the canonical idempotency key for a campaign from the target
/// binary's bytes. PROMPT §7.
pub fn derive_idempotency_key(target_bytes: &[u8]) -> String {
    use sha2::Digest;
    let mut h = sha2::Sha256::new();
    h.update(target_bytes);
    format!("fuzz:{}", hex::encode(h.finalize()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn idempotency_key_is_stable() {
        let a = derive_idempotency_key(b"deadbeef");
        let b = derive_idempotency_key(b"deadbeef");
        let c = derive_idempotency_key(b"cafebabe");
        assert_eq!(a, b, "same bytes -> same key");
        assert_ne!(a, c, "different bytes -> different key");
        assert!(a.starts_with("fuzz:"));
        assert_eq!(a.len(), "fuzz:".len() + 64);
    }
}
