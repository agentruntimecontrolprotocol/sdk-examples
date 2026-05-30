//! Coverage bitmap. Real libFuzzer hands us a `__sanitizer_cov_8bit_counters`
//! region; here we represent it as a fixed-size Vec<u8> and `absorb`
//! returns the count of new bits seen.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Bitmap {
    bytes: Vec<u8>,
}

impl Bitmap {
    pub fn with_capacity(cap_bits: usize) -> Self {
        let len = (cap_bits + 7) / 8;
        Self { bytes: vec![0u8; len] }
    }

    pub fn capacity(&self) -> usize {
        self.bytes.len() * 8
    }

    pub fn popcount(&self) -> u32 {
        self.bytes.iter().map(|b| b.count_ones()).sum()
    }

    /// Merge `delta` into self. Returns `Some(new_edges)` if any new bits
    /// became set, else `None`.
    pub fn absorb(&mut self, delta: &Bitmap) -> Option<u32> {
        // Tolerate length mismatch by extending the smaller side.
        if delta.bytes.len() > self.bytes.len() {
            self.bytes.resize(delta.bytes.len(), 0);
        }
        let mut new_edges = 0u32;
        for (i, db) in delta.bytes.iter().enumerate() {
            let before = self.bytes[i];
            let after = before | db;
            new_edges += (after & !before).count_ones();
            self.bytes[i] = after;
        }
        if new_edges == 0 { None } else { Some(new_edges) }
    }

    pub fn as_bytes(&self) -> &[u8] { &self.bytes }

    pub fn from_bytes(bytes: Vec<u8>) -> Self { Self { bytes } }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn absorb_reports_new_edges() {
        let mut a = Bitmap::with_capacity(64);
        let b = Bitmap::from_bytes(vec![0b0000_0001, 0, 0, 0, 0, 0, 0, 0]);
        assert_eq!(a.absorb(&b), Some(1));
        assert_eq!(a.popcount(), 1);
    }

    #[test]
    fn absorb_returns_none_when_no_new_edges() {
        let mut a = Bitmap::from_bytes(vec![0b1111_1111, 0, 0, 0, 0, 0, 0, 0]);
        let b = Bitmap::from_bytes(vec![0b0000_0011, 0, 0, 0, 0, 0, 0, 0]);
        assert_eq!(a.absorb(&b), None);
    }

    #[test]
    fn absorb_accumulates_across_calls() {
        let mut a = Bitmap::with_capacity(64);
        a.absorb(&Bitmap::from_bytes(vec![0b0000_0011, 0, 0, 0, 0, 0, 0, 0]));
        let r = a.absorb(&Bitmap::from_bytes(vec![0b0000_1111, 0, 0, 0, 0, 0, 0, 0]));
        assert_eq!(r, Some(2), "only 2 bits were new the second time");
        assert_eq!(a.popcount(), 4);
    }
}
