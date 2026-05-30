//! Candidate inputs and the corpus that retains the ones with novel coverage.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Candidate {
    pub bytes: Vec<u8>,
    pub origin: String,
}

impl Candidate {
    pub fn new(bytes: Vec<u8>, origin: impl Into<String>) -> Self {
        Self { bytes, origin: origin.into() }
    }
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct Corpus {
    pub items: Vec<Candidate>,
}

impl Corpus {
    pub fn add(&mut self, c: Candidate) {
        self.items.push(c);
    }
    pub fn len(&self) -> usize { self.items.len() }
    pub fn is_empty(&self) -> bool { self.items.is_empty() }
}
