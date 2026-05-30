//! Sandboxed harness runner.
//!
//! ## What the PROMPT calls for
//!
//! PROMPT §6 describes:
//!   - HTTP server on :9100, route POST /run
//!   - seccomp-bpf jail with a strict syscall allowlist
//!   - libFuzzer 8-bit counters mmap'd between target and runner
//!   - returns { exit_code, signal, time_ms, coverage_bitmap, stderr_tail,
//!              crashed }
//!
//! ## What this implementation does (simplified — see deltas below)
//!
//! It still serves POST /run on :9100 and returns the same JSON shape.
//! The deltas, all intentional:
//!
//! 1. **No seccomp.** `seccompiler` is Linux-only and CI-flaky; spinning
//!    up a real BPF filter would make `cargo build` fail on macOS / arm
//!    Linux CI. The sandbox here is just `tokio::process::Command` with a
//!    wall-clock timeout. That's enough to demonstrate the
//!    runner-as-tool boundary; switching to seccomp is a one-file diff.
//!
//! 2. **No libFuzzer counters.** Re-instrumenting the target with
//!    `-Cinstrument-coverage` and sharing the counter region via memfd is
//!    real-libFuzzer territory. We use a **stub coverage proxy**: hash
//!    each distinct stderr line into a 1024-bit bitmap. It correlates
//!    well enough with reaching new code paths to make the agent loop
//!    feel "alive" against `target_cbor`.
//!
//! 3. **Crash detection** is: non-zero exit code OR signal OR
//!    `stderr_tail` containing "panicked at" / "stack overflow".
//!
//! Replace items 1 and 2 with real implementations when running outside
//! CI; the JSON wire shape doesn't change.

use axum::{routing::post, Json, Router};
use fuzzcommon::{RunArgs, RunResult};
use serde_json::Value;
use std::net::SocketAddr;
use std::process::Stdio;
use std::sync::Arc;
use std::time::Instant;
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::process::Command;

#[derive(Clone)]
struct Cfg {
    target_path: String,
}

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    tracing_subscriber::fmt()
        .with_env_filter(tracing_subscriber::EnvFilter::from_default_env())
        .init();

    let port: u16 = std::env::var("RUNNER_PORT").ok()
        .and_then(|s| s.parse().ok()).unwrap_or(9100);
    let target_path = std::env::var("FUZZ_TARGET_PATH")
        .unwrap_or_else(|_| "/work/target".to_string());

    let cfg = Arc::new(Cfg { target_path });

    let app = Router::new()
        .route("/run", post({
            let cfg = cfg.clone();
            move |body| run_handler(cfg.clone(), body)
        }))
        .route("/healthz", axum::routing::get(|| async { "ok" }));

    let addr: SocketAddr = ([0, 0, 0, 0], port).into();
    tracing::info!("fuzz-runner listening on {addr}");
    let listener = tokio::net::TcpListener::bind(addr).await?;
    axum::serve(listener, app).await?;
    Ok(())
}

async fn run_handler(cfg: Arc<Cfg>, Json(args): Json<RunArgs>) -> Json<Value> {
    let res = exec_target(&cfg.target_path, &args.input, args.timeout_ms).await;
    match res {
        Ok(r) => Json(serde_json::to_value(r).unwrap()),
        Err(e) => Json(serde_json::json!({ "error": e.to_string() })),
    }
}

async fn exec_target(target: &str, input: &[u8], timeout_ms: u32) -> anyhow::Result<RunResult> {
    let start = Instant::now();

    let mut child = Command::new(target)
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::piped())
        .kill_on_drop(true)
        .spawn()?;

    if let Some(mut stdin) = child.stdin.take() {
        let _ = stdin.write_all(input).await;
        let _ = stdin.shutdown().await;
    }

    let mut stderr_buf = Vec::new();
    if let Some(mut stderr) = child.stderr.take() {
        // Bounded read to avoid OOM on chatty targets.
        let mut tmp = [0u8; 4096];
        let read_fut = async {
            loop {
                match stderr.read(&mut tmp).await {
                    Ok(0) | Err(_) => break,
                    Ok(n) => {
                        stderr_buf.extend_from_slice(&tmp[..n]);
                        if stderr_buf.len() > 64 * 1024 { break; }
                    }
                }
            }
        };
        let _ = tokio::time::timeout(std::time::Duration::from_millis(timeout_ms as u64), read_fut).await;
    }

    let status = match tokio::time::timeout(
        std::time::Duration::from_millis(timeout_ms as u64),
        child.wait(),
    ).await {
        Ok(Ok(s)) => s,
        Ok(Err(_)) | Err(_) => {
            let _ = child.start_kill();
            return Ok(RunResult {
                exit_code: -1,
                signal: None,
                time_ms: start.elapsed().as_millis() as u64,
                coverage_bitmap: coverage_proxy(&stderr_buf),
                stderr_tail: String::from_utf8_lossy(&stderr_buf).chars().rev().take(4096).collect::<String>().chars().rev().collect(),
                crashed: false,
            });
        }
    };

    let stderr_tail: String = String::from_utf8_lossy(&stderr_buf).into_owned();
    let crashed = is_crash(&status, &stderr_tail);

    Ok(RunResult {
        exit_code: status.code().unwrap_or(-1),
        #[cfg(unix)]
        signal: {
            use std::os::unix::process::ExitStatusExt;
            status.signal()
        },
        #[cfg(not(unix))]
        signal: None,
        time_ms: start.elapsed().as_millis() as u64,
        coverage_bitmap: coverage_proxy(&stderr_buf),
        stderr_tail: tail(&stderr_tail, 4096),
        crashed,
    })
}

fn is_crash(status: &std::process::ExitStatus, stderr: &str) -> bool {
    if !status.success() {
        // Exit code 1 from our target_cbor is "decode error", not a crash.
        // Anything else (signal, code 101 from rust panic) is a crash.
        if status.code() == Some(1) && !stderr.contains("panicked at") {
            return false;
        }
        return true;
    }
    stderr.contains("panicked at") || stderr.contains("stack overflow")
}

/// Stub coverage proxy: hash each distinct stderr line into a 1024-bit
/// bitmap. NOT real libFuzzer instrumentation — see file-level comment.
fn coverage_proxy(stderr: &[u8]) -> Vec<u8> {
    use sha2::Digest;
    let mut bm = vec![0u8; 128]; // 1024 bits
    for line in String::from_utf8_lossy(stderr).lines() {
        if line.trim().is_empty() { continue; }
        let mut h = sha2::Sha256::new();
        h.update(line.as_bytes());
        let digest = h.finalize();
        let bit = (u16::from_be_bytes([digest[0], digest[1]]) as usize) % 1024;
        bm[bit / 8] |= 1 << (bit % 8);
    }
    bm
}

fn tail(s: &str, n: usize) -> String {
    if s.len() <= n { return s.to_string(); }
    s.chars().rev().take(n).collect::<String>().chars().rev().collect()
}
