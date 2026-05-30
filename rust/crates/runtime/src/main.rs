//! The `fuzz.explore` agent host.
//!
//! Wire shape follows PROMPT §5. The `arcp` references here go through
//! the local `arcp-stubs` crate; in production replace the import with
//! the real `arcp` crate and delete the stub.

use anyhow::Result;
use arcp_stubs::{
    FileStore, InferenceOpts, JobContext, Log, Metric, Progress, ResponseFormat, Runtime, Status,
    Thought, ArtifactRef,
};
use fuzzcommon::{
    prompt::{build_strategy_prompt, CoverageSummary},
    BinaryMap, FuzzJob, FuzzReport, FuzzState, Persona, RunArgs, RunResult, StrategyPlan,
    STRATEGY_SCHEMA,
};
use rand::SeedableRng;
use std::sync::Arc;
use tokio::sync::Mutex;

#[tokio::main]
async fn main() -> Result<()> {
    tracing_subscriber::fmt()
        .with_env_filter(tracing_subscriber::EnvFilter::try_from_default_env()
            .unwrap_or_else(|_| tracing_subscriber::EnvFilter::new("info")))
        .init();

    let host = std::env::var("ARCP_RUNTIME_HOST").unwrap_or_else(|_| "0.0.0.0".into());
    let port: u16 = std::env::var("ARCP_RUNTIME_PORT").ok()
        .and_then(|s| s.parse().ok()).unwrap_or(8080);
    let path = std::env::var("ARCP_RUNTIME_PATH").unwrap_or_else(|_| "/arcp".into());
    let auth = std::env::var("ARCP_AUTH_TOKEN").unwrap_or_default();
    let store_path = std::env::var("RUNTIME_STORE").unwrap_or_else(|_| "/data/fuzz.db".into());

    let rt = Runtime::builder()
        .listen(host)
        .port(port)
        .path(path)
        .auth_token(auth)
        .store(FileStore::open(&store_path)?)
        .build();

    rt.register_agent("fuzz.explore");

    // The stub's `serve` parks forever. The real SDK dispatches to
    // `fuzz_agent` per incoming job.  For local testing we kick a one-shot
    // job ourselves if ONE_SHOT=1.
    if std::env::var("ONE_SHOT").as_deref() == Ok("1") {
        let input = FuzzJob {
            target_path: std::env::var("FUZZ_TARGET_PATH").unwrap_or_else(|_| "/work/target".into()),
            seed_corpus: std::env::var("FUZZ_SEED_CORPUS").unwrap_or_else(|_| "/work/seed_corpus".into()),
            run_timeout_ms: std::env::var("FUZZ_RUN_TIMEOUT_MS").ok()
                .and_then(|s| s.parse().ok()).unwrap_or(250),
        };
        let (ctx, mut rx) = JobContext::new("one-shot");
        wire_tools_and_inference(&ctx).await?;
        let drain = tokio::spawn(async move {
            while let Some(e) = rx.recv().await {
                tracing::info!("event: {}", serde_json::to_string(&e).unwrap_or_default());
            }
        });
        let report = fuzz_agent(ctx, input).await?;
        tracing::info!("final report: {:?}", report);
        drain.abort();
        return Ok(());
    }

    rt.serve().await
}

/// Wire up the `harness.run` tool (delegating to the runner over HTTP) and
/// the inference handler (delegating to Ollama). For tests, the same
/// context can be wired against in-process fakes.
pub async fn wire_tools_and_inference(ctx: &JobContext) -> Result<()> {
    let runner_url = std::env::var("RUNNER_URL")
        .unwrap_or_else(|_| "http://harness-runner:9100/run".into());
    let client = reqwest::Client::new();

    let runner_url_cloned = runner_url.clone();
    let client_cloned = client.clone();
    ctx.register_tool("harness.run", move |args: serde_json::Value| {
        let url = runner_url_cloned.clone();
        let client = client_cloned.clone();
        async move {
            let args: RunArgs = serde_json::from_value(args)?;
            let res = client.post(&url).json(&args).send().await?;
            let v: serde_json::Value = res.json().await?;
            Ok(v)
        }
    }).await;

    let ollama_url = std::env::var("OLLAMA_URL").unwrap_or_else(|_| "http://ollama:11434".into());
    let ollama_model = std::env::var("OLLAMA_MODEL").unwrap_or_else(|_| "qwen2.5:1.5b-instruct".into());
    let client_for_ollama = client.clone();
    ctx.set_inference_handler(move |prompt: String, _opts: InferenceOpts| {
        let url = format!("{}/api/generate", ollama_url.trim_end_matches('/'));
        let model = ollama_model.clone();
        let client = client_for_ollama.clone();
        async move {
            let body = serde_json::json!({
                "model": model,
                "prompt": prompt,
                "format": "json",
                "stream": false,
            });
            let res = client.post(&url).json(&body).send().await?;
            let v: serde_json::Value = res.json().await?;
            let text = v.get("response").and_then(|s| s.as_str()).unwrap_or("").to_string();
            Ok(arcp_stubs::InferenceResult {
                text,
                usage: arcp_stubs::InferenceUsage {
                    usd: 0.0007,
                    input_tokens: 600,
                    output_tokens: 250,
                },
            })
        }
    }).await;

    // Seed the budgets: PROMPT §4 — USD + credits.
    let usd = std::env::var("FUZZ_BUDGET_USD").ok().and_then(|s| s.parse().ok()).unwrap_or(1.00);
    let execs = std::env::var("FUZZ_BUDGET_EXECS").ok().and_then(|s| s.parse().ok()).unwrap_or(50000.0);
    ctx.set_budget("USD", usd).await;
    ctx.set_budget("credits", execs).await;
    Ok(())
}

/// The agent — mirrors PROMPT §5 verbatim where possible.
pub async fn fuzz_agent(ctx: JobContext, input: FuzzJob) -> Result<FuzzReport> {
    ctx.emit(Status::new("analyzing_binary"));
    let target_bytes = tokio::fs::read(&input.target_path).await.unwrap_or_default();
    let map = BinaryMap::analyze_stub(&input.target_path, &target_bytes);

    let mut state = ctx.load_state::<FuzzState>().await?
        .unwrap_or_else(|| FuzzState::seed_from(&map, &input.seed_corpus));

    ctx.emit(Status::new("seeding_corpus"));
    ctx.emit(Log::info(format!("seed corpus has {} entries", state.corpus.len())));
    ctx.emit(Status::new("mutating"));

    let rng = Arc::new(Mutex::new(rand::rngs::StdRng::seed_from_u64(0xC0FFEE)));
    let mut persona_idx = 0usize;

    loop {
        let cov = CoverageSummary {
            edges_covered: state.bitmap.popcount(),
            edges_total: state.bitmap.capacity() as u32,
            corpus_size: state.corpus.len(),
            unique_crashes: state.crashes.unique(),
        };
        let persona = Persona::all()[persona_idx % Persona::all().len()];
        persona_idx += 1;
        let prompt = build_strategy_prompt(&map, &state.recent_findings, &cov, persona);

        let inference = ctx.inference(prompt, InferenceOpts {
            model: "tier-fast/qwen2.5-1.5b",
            max_tokens: 512,
            response_format: ResponseFormat::Json(STRATEGY_SCHEMA),
        }).await?;
        ctx.emit(Metric::cost("cost.inference", inference.usage.usd, "USD"));
        ctx.decrement_budget("USD", inference.usage.usd).await;

        let plan: StrategyPlan = serde_json::from_str(&inference.text).unwrap_or(StrategyPlan {
            reasoning: "model returned malformed JSON; falling back to seed mutations".into(),
            candidates: vec![],
        });
        ctx.emit(Thought::new(&plan.reasoning));

        let candidates = {
            let mut g = rng.lock().await;
            plan.candidates(&mut *g)
        };

        // If the model gave us nothing usable, mutate from corpus by flipping bytes.
        let candidates = if candidates.is_empty() && !state.corpus.is_empty() {
            let seed = state.corpus.items[0].bytes.clone();
            vec![fuzzcommon::Candidate::new(seed, "fallback-mutator")]
        } else { candidates };

        for cand in candidates {
            let result: RunResult = ctx.tool_call("harness.run", &RunArgs {
                input: cand.bytes.clone(),
                timeout_ms: input.run_timeout_ms,
            }).await?;

            ctx.emit(Metric::counter("harness.exec", 1.0, "credits"));
            ctx.decrement_budget("credits", 1.0).await;

            let delta = fuzzcommon::Bitmap::from_bytes(result.coverage_bitmap.clone());
            if let Some(new_edges) = state.bitmap.absorb(&delta) {
                state.corpus.add(cand.clone());
                ctx.emit(Metric::gauge("coverage.edges", state.bitmap.popcount() as f64, "edges"));
                ctx.emit(Progress::new(state.bitmap.popcount() as i64, Some(state.bitmap.capacity() as i64), Some("edges".into())));
                ctx.emit(Log::info(format!("+{new_edges} new edges from {} bytes ({})", cand.bytes.len(), cand.origin)));
                state.recent_findings.push(format!("+{new_edges} edges via {}", cand.origin));
                if state.recent_findings.len() > 32 { state.recent_findings.remove(0); }
            }

            if result.crashed {
                let blob = ctx.upload(&cand.bytes, "application/x-fuzz-crash").await?;
                let is_new = state.crashes.record(&blob.uri, &result.stderr_tail);
                if is_new {
                    ctx.emit(ArtifactRef::new(blob));
                    ctx.emit(Metric::gauge("crashes.unique", state.crashes.unique() as f64, "crashes"));
                    state.recent_findings.push(format!("CRASH via {}", cand.origin));
                }
            }
        }

        state.strategy_rounds += 1;
        ctx.save_state(&state).await?;

        if ctx.budget_remaining().await?.is_empty_in_any() {
            ctx.emit(Status::new("budget_exhausted"));
            break;
        }
        // Hard cap for the one-shot mode so demos don't loop forever.
        if std::env::var("ONE_SHOT").as_deref() == Ok("1") && state.strategy_rounds >= 1 {
            ctx.emit(Status::new("one_shot_complete"));
            break;
        }
    }

    Ok(state.into_report())
}
