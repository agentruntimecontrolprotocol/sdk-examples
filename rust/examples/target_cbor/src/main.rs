//! Read input from stdin (or argv[1]) and run the decoder. If it crashes,
//! the runner observes a non-zero exit + signal.

use std::io::Read;

fn main() {
    let mut buf = Vec::new();
    let args: Vec<String> = std::env::args().collect();
    if args.len() >= 2 {
        buf = std::fs::read(&args[1]).expect("failed to read input file");
    } else {
        std::io::stdin().read_to_end(&mut buf).expect("stdin read");
    }
    match target_cbor::decode(&buf) {
        Ok(v) => {
            // Print a one-liner so the runner can observe coverage proxy.
            eprintln!("ok: {:?}", std::mem::discriminant(&v));
        }
        Err(e) => {
            eprintln!("err: {:?}", e);
            std::process::exit(1);
        }
    }
}
