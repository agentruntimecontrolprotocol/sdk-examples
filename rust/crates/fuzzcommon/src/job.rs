//! Job input/output and the runner's wire types.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FuzzJob {
    pub target_path: String,
    pub seed_corpus: String,
    pub run_timeout_ms: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FuzzReport {
    pub edges_covered: u32,
    pub corpus_size: usize,
    pub unique_crashes: usize,
    pub stop_reason: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RunArgs {
    /// Input bytes for this execution. Sent base64-encoded over JSON.
    #[serde(with = "crate::job::b64")]
    pub input: Vec<u8>,
    pub timeout_ms: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RunResult {
    pub exit_code: i32,
    pub signal: Option<i32>,
    pub time_ms: u64,
    /// Coverage bitmap delta, base64'd.
    #[serde(with = "crate::job::b64")]
    pub coverage_bitmap: Vec<u8>,
    pub stderr_tail: String,
    pub crashed: bool,
}

pub(crate) mod b64 {
    use base64::Engine;
    use serde::{Deserialize, Deserializer, Serializer};
    pub fn serialize<S: Serializer>(v: &[u8], s: S) -> Result<S::Ok, S::Error> {
        s.serialize_str(&base64::engine::general_purpose::STANDARD.encode(v))
    }
    pub fn deserialize<'de, D: Deserializer<'de>>(d: D) -> Result<Vec<u8>, D::Error> {
        let s = String::deserialize(d)?;
        base64::engine::general_purpose::STANDARD
            .decode(s.as_bytes())
            .map_err(serde::de::Error::custom)
    }
}
