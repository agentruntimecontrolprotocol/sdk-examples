//! JSON schema and parsed shape of the model's strategy response.

use crate::Candidate;
use base64::Engine;
use serde::{Deserialize, Serialize};

pub const STRATEGY_SCHEMA: &str = r#"{
  "type": "object",
  "required": ["reasoning", "candidates"],
  "properties": {
    "reasoning": { "type": "string" },
    "candidates": {
      "type": "array",
      "maxItems": 20,
      "items": {
        "type": "object",
        "required": ["bytes_b64", "rationale"],
        "properties": {
          "bytes_b64": { "type": "string" },
          "rationale": { "type": "string" }
        }
      }
    }
  }
}"#;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StrategyPlan {
    pub reasoning: String,
    pub candidates: Vec<PlanItem>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PlanItem {
    pub bytes_b64: String,
    pub rationale: String,
}

impl StrategyPlan {
    /// Materialise the plan into Candidate byte arrays. Invalid base64 is
    /// silently dropped — the model often emits half-finished entries.
    pub fn candidates(&self, _rng: &mut impl rand::RngCore) -> Vec<Candidate> {
        self.candidates
            .iter()
            .filter_map(|p| {
                base64::engine::general_purpose::STANDARD
                    .decode(p.bytes_b64.as_bytes())
                    .ok()
                    .map(|b| Candidate::new(b, format!("model:{}", truncate(&p.rationale, 64))))
            })
            .collect()
    }
}

fn truncate(s: &str, n: usize) -> String {
    s.chars().take(n).collect()
}
