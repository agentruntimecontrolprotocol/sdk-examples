//! "Persona" describes which mutation/reasoning style the LLM should adopt
//! during a strategy round. Picked round-robin so the corpus stays diverse.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq)]
pub enum Persona {
    LengthConfusionHunter,
    EncodingPedant,
    DepthBomber,
    BoundaryProbe,
}

impl Persona {
    pub fn all() -> &'static [Persona] {
        &[
            Persona::LengthConfusionHunter,
            Persona::EncodingPedant,
            Persona::DepthBomber,
            Persona::BoundaryProbe,
        ]
    }

    pub fn description(&self) -> &'static str {
        match self {
            Persona::LengthConfusionHunter =>
                "Looks for inputs where declared length doesn't match payload length.",
            Persona::EncodingPedant =>
                "Permutes byte-level encoding (UTF-8, varints, magic prefixes).",
            Persona::DepthBomber =>
                "Maximises nesting depth to hit recursion-limit and stack issues.",
            Persona::BoundaryProbe =>
                "Pokes integer bounds: 0, 1, MAX, MAX+1, negative-as-unsigned.",
        }
    }
}
