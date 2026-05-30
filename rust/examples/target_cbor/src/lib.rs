//! Deliberately-buggy CBOR-ish decoder. PROMPT §6 / §11.
//!
//! Wire format (simplified, NOT real CBOR):
//!   byte  0    : magic 0xC0
//!   byte  1    : type tag (0=u32, 1=array, 2=map, 3=bytes)
//!   bytes 2..6 : length (u32 little-endian, only used for types 1/2/3)
//!   ...payload follows.
//!
//! The bug — a length-confusion at nesting depth 6 — lives in
//! [`decode_array`]. When recursion depth hits 6, the outer length is used
//! to slice the buffer without re-validating that the inner payload fits.
//! For a hand-crafted nested array with an inflated u32 length at depth 6,
//! the decoder panics with "index out of bounds" inside [`take`].
//!
//! "Random fuzzers throw bytes at a wall. This one *reads* the binary [...]
//! and trips crashes random bytes never reach." This bug is the proof.

use std::fmt;

pub const MAGIC: u8 = 0xC0;

#[derive(Debug, Clone, PartialEq)]
pub enum Value {
    U32(u32),
    Array(Vec<Value>),
    Map(Vec<(Value, Value)>),
    Bytes(Vec<u8>),
}

#[derive(Debug)]
pub enum DecodeError {
    BadMagic,
    UnknownTag(u8),
    Truncated,
}

impl fmt::Display for DecodeError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result { write!(f, "{:?}", self) }
}
impl std::error::Error for DecodeError {}

pub fn decode(input: &[u8]) -> Result<Value, DecodeError> {
    let mut p = Parser { buf: input, pos: 0, depth: 0 };
    p.expect_magic()?;
    p.decode_value()
}

struct Parser<'a> {
    buf: &'a [u8],
    pos: usize,
    depth: u32,
}

impl<'a> Parser<'a> {
    fn expect_magic(&mut self) -> Result<(), DecodeError> {
        if self.take(1)?.first().copied() != Some(MAGIC) {
            return Err(DecodeError::BadMagic);
        }
        Ok(())
    }

    fn take(&mut self, n: usize) -> Result<&'a [u8], DecodeError> {
        if self.pos + n > self.buf.len() {
            return Err(DecodeError::Truncated);
        }
        let s = &self.buf[self.pos..self.pos + n];
        self.pos += n;
        Ok(s)
    }

    fn read_u32(&mut self) -> Result<u32, DecodeError> {
        let b = self.take(4)?;
        Ok(u32::from_le_bytes([b[0], b[1], b[2], b[3]]))
    }

    fn decode_value(&mut self) -> Result<Value, DecodeError> {
        let tag = self.take(1)?[0];
        match tag {
            0 => Ok(Value::U32(self.read_u32()?)),
            1 => self.decode_array(),
            2 => self.decode_map(),
            3 => {
                let n = self.read_u32()? as usize;
                Ok(Value::Bytes(self.take(n)?.to_vec()))
            }
            other => Err(DecodeError::UnknownTag(other)),
        }
    }

    fn decode_array(&mut self) -> Result<Value, DecodeError> {
        self.depth += 1;
        let len = self.read_u32()? as usize;

        // ---- THE BUG ----------------------------------------------------
        // At depth >= 6 we "trust" the declared length and pre-allocate a
        // slice view without checking it fits. Subsequent element reads
        // index past `buf.len()` and the unchecked `self.buf[self.pos + n]`
        // path (via the fast path below) panics.
        //
        // At depths < 6 we go through the safe `take` path that returns
        // Truncated.
        if self.depth >= 6 {
            // Direct indexing — panics on out-of-bounds for crafted inputs.
            let mut out = Vec::with_capacity(len.min(16));
            for _ in 0..len {
                // Tag byte fetched via direct index; the panic site.
                let _tag = self.buf[self.pos];
                self.pos += 1;
                // Pretend each element is a single byte u32 (not standard;
                // this is "format confusion" relative to the depth<6 path).
                out.push(Value::U32(self.buf[self.pos] as u32));
                self.pos += 1;
            }
            self.depth -= 1;
            return Ok(Value::Array(out));
        }
        // -----------------------------------------------------------------

        let mut out = Vec::with_capacity(len.min(1024));
        for _ in 0..len {
            out.push(self.decode_value()?);
        }
        self.depth -= 1;
        Ok(Value::Array(out))
    }

    fn decode_map(&mut self) -> Result<Value, DecodeError> {
        self.depth += 1;
        let len = self.read_u32()? as usize;
        let mut out = Vec::with_capacity(len.min(1024));
        for _ in 0..len {
            let k = self.decode_value()?;
            let v = self.decode_value()?;
            out.push((k, v));
        }
        self.depth -= 1;
        Ok(Value::Map(out))
    }
}

/// Build the canonical "length-confusion at depth 6" exploit. Nested arrays
/// each containing one inner array, six deep, with the innermost length set
/// to u32::MAX so the depth-6 fast path indexes past the buffer end.
pub fn craft_length_confusion_input() -> Vec<u8> {
    let mut out = vec![MAGIC];
    // 5 outer arrays each of length 1.
    for _ in 0..5 {
        out.push(1); // tag = array
        out.extend_from_slice(&1u32.to_le_bytes());
    }
    // 6th-depth array with bogus length so the fast path under-runs.
    out.push(1);
    out.extend_from_slice(&u32::MAX.to_le_bytes());
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    #[should_panic]
    fn length_confusion_at_depth_6_panics() {
        let exploit = craft_length_confusion_input();
        // decode() returns Result for "nice" errors; the buggy path
        // bypasses the safe `take` and indexes the slice directly. This
        // should panic with index-out-of-bounds.
        let _ = decode(&exploit);
    }

    #[test]
    fn shallow_input_is_safe() {
        // tag=u32 with payload 0xCAFEBABE
        let mut input = vec![MAGIC, 0];
        input.extend_from_slice(&0xCAFEBABE_u32.to_le_bytes());
        assert_eq!(decode(&input).unwrap(), Value::U32(0xCAFEBABE));
    }

    #[test]
    fn truncated_array_at_low_depth_is_error_not_panic() {
        // Array, len=10, no payload.
        let mut input = vec![MAGIC, 1];
        input.extend_from_slice(&10u32.to_le_bytes());
        assert!(matches!(decode(&input), Err(DecodeError::Truncated)));
    }
}
