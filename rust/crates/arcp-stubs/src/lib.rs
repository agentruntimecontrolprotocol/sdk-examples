//! Minimal stand-in for the parts of the published `arcp` crate that this
//! example relies on.
//!
//! Replace this whole crate with the real `arcp` crate when the corresponding
//! ergonomic builder / job-context API is published. The published crate
//! today exposes `arcp_runtime::ARCPRuntime` and `arcp_client::ARCPClient`
//! at a lower level; this stub wraps them in the shape the PROMPT calls for
//! so the example reads cleanly.
//!
//! Every public item is part of the same stand-in. Search:
//!     // TODO: replace with real SDK API when published
// TODO: replace with real SDK API when published — entire crate.

use anyhow::Result;
use serde::{de::DeserializeOwned, Deserialize, Serialize};
use std::collections::HashMap;
use std::future::Future;
use std::pin::Pin;
use std::sync::Arc;
use tokio::sync::{mpsc, Mutex};

pub type BoxFuture<'a, T> = Pin<Box<dyn Future<Output = T> + Send + 'a>>;

/// Re-exported message constructors. Mirrors `arcp::messages::*`.
pub mod messages {
    use super::*;

    #[derive(Debug, Clone, Serialize, Deserialize)]
    pub struct Status { pub phase: String }
    impl Status { pub fn new(phase: impl Into<String>) -> Self { Self { phase: phase.into() } } }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    pub struct Thought { pub text: String }
    impl Thought { pub fn new(text: impl Into<String>) -> Self { Self { text: text.into() } } }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    pub struct Log { pub level: String, pub message: String }
    impl Log { pub fn info(message: impl Into<String>) -> Self { Self { level: "info".into(), message: message.into() } } }

    #[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
    pub enum MetricKind { Counter, Gauge, Cost }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    pub struct Metric { pub name: String, pub value: f64, pub unit: String, pub kind: MetricKind }
    impl Metric {
        pub fn counter(n: impl Into<String>, v: f64, u: impl Into<String>) -> Self {
            Self { name: n.into(), value: v, unit: u.into(), kind: MetricKind::Counter }
        }
        pub fn gauge(n: impl Into<String>, v: f64, u: impl Into<String>) -> Self {
            Self { name: n.into(), value: v, unit: u.into(), kind: MetricKind::Gauge }
        }
        pub fn cost(n: impl Into<String>, v: f64, u: impl Into<String>) -> Self {
            Self { name: n.into(), value: v, unit: u.into(), kind: MetricKind::Cost }
        }
    }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    pub struct Progress { pub current: i64, pub total: Option<i64>, pub units: Option<String> }
    impl Progress {
        pub fn new(current: i64, total: Option<i64>, units: Option<String>) -> Self {
            Self { current, total, units }
        }
    }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    pub struct BlobRef {
        pub uri: String,
        pub content_type: String,
        pub byte_size: u64,
        pub sha256: String,
    }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    pub struct ArtifactRef { pub blob: BlobRef }
    impl ArtifactRef { pub fn new(blob: BlobRef) -> Self { Self { blob } } }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(tag = "type")]
    pub enum Event {
        Status(Status),
        Thought(Thought),
        Log(Log),
        Metric(Metric),
        Progress(Progress),
        ArtifactRef(ArtifactRef),
    }

    impl From<Status> for Event { fn from(v: Status) -> Self { Event::Status(v) } }
    impl From<Thought> for Event { fn from(v: Thought) -> Self { Event::Thought(v) } }
    impl From<Log> for Event { fn from(v: Log) -> Self { Event::Log(v) } }
    impl From<Metric> for Event { fn from(v: Metric) -> Self { Event::Metric(v) } }
    impl From<Progress> for Event { fn from(v: Progress) -> Self { Event::Progress(v) } }
    impl From<ArtifactRef> for Event { fn from(v: ArtifactRef) -> Self { Event::ArtifactRef(v) } }
}

pub use messages::*;

pub struct InferenceOpts {
    pub model: &'static str,
    pub max_tokens: u32,
    pub response_format: ResponseFormat,
}

pub enum ResponseFormat {
    Text,
    Json(&'static str),
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct InferenceUsage {
    pub usd: f64,
    pub input_tokens: u32,
    pub output_tokens: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct InferenceResult {
    pub text: String,
    pub usage: InferenceUsage,
}

#[derive(Debug, Clone, Default)]
pub struct Budget {
    pub remaining: HashMap<String, f64>,
}
impl Budget {
    pub fn is_empty_in_any(&self) -> bool {
        !self.remaining.is_empty() && self.remaining.values().any(|v| *v <= 0.0)
    }
}

pub trait JobStore: Send + Sync {
    fn load(&self, key: &str) -> Result<Option<Vec<u8>>>;
    fn store(&self, key: &str, value: &[u8]) -> Result<()>;
}

pub struct FileStore { inner: Arc<std::sync::Mutex<HashMap<String, Vec<u8>>>> }
impl FileStore {
    pub fn open(_path: impl AsRef<std::path::Path>) -> Result<Self> {
        Ok(Self { inner: Arc::new(std::sync::Mutex::new(HashMap::new())) })
    }
}
impl JobStore for FileStore {
    fn load(&self, key: &str) -> Result<Option<Vec<u8>>> {
        Ok(self.inner.lock().unwrap().get(key).cloned())
    }
    fn store(&self, key: &str, value: &[u8]) -> Result<()> {
        self.inner.lock().unwrap().insert(key.into(), value.to_vec());
        Ok(())
    }
}

type ToolHandler = Arc<dyn Fn(serde_json::Value) -> BoxFuture<'static, Result<serde_json::Value>> + Send + Sync>;
type InferenceHandler = Arc<dyn Fn(String, InferenceOpts) -> BoxFuture<'static, Result<InferenceResult>> + Send + Sync>;

pub struct JobContext {
    pub job_id: String,
    sender: mpsc::UnboundedSender<Event>,
    state: Arc<Mutex<HashMap<String, Vec<u8>>>>,
    budget: Arc<Mutex<Budget>>,
    tools: Arc<Mutex<HashMap<String, ToolHandler>>>,
    inference_handler: Arc<Mutex<Option<InferenceHandler>>>,
}

impl JobContext {
    pub fn new(job_id: impl Into<String>) -> (Self, mpsc::UnboundedReceiver<Event>) {
        let (tx, rx) = mpsc::unbounded_channel();
        let ctx = Self {
            job_id: job_id.into(),
            sender: tx,
            state: Arc::new(Mutex::new(HashMap::new())),
            budget: Arc::new(Mutex::new(Budget::default())),
            tools: Arc::new(Mutex::new(HashMap::new())),
            inference_handler: Arc::new(Mutex::new(None)),
        };
        (ctx, rx)
    }

    pub fn emit<E: Into<Event>>(&self, e: E) {
        let _ = self.sender.send(e.into());
    }

    pub async fn set_budget(&self, key: &str, amount: f64) {
        self.budget.lock().await.remaining.insert(key.into(), amount);
    }

    pub async fn decrement_budget(&self, key: &str, amount: f64) {
        let mut b = self.budget.lock().await;
        if let Some(v) = b.remaining.get_mut(key) {
            *v -= amount;
        }
    }

    pub async fn set_inference_handler<H, Fut>(&self, h: H)
    where
        H: Fn(String, InferenceOpts) -> Fut + Send + Sync + 'static,
        Fut: Future<Output = Result<InferenceResult>> + Send + 'static,
    {
        let wrapped: InferenceHandler = Arc::new(move |p, o| Box::pin(h(p, o)));
        *self.inference_handler.lock().await = Some(wrapped);
    }

    pub async fn inference(&self, prompt: String, opts: InferenceOpts) -> Result<InferenceResult> {
        let handler = self.inference_handler.lock().await.clone();
        if let Some(h) = handler {
            return h(prompt, opts).await;
        }
        // Deterministic stub fallback.
        Ok(InferenceResult {
            text: r#"{"reasoning":"stub","candidates":[]}"#.to_string(),
            usage: InferenceUsage { usd: 0.0001, input_tokens: 50, output_tokens: 20 },
        })
    }

    pub async fn tool_call<A: Serialize, R: DeserializeOwned>(&self, name: &str, args: &A) -> Result<R> {
        let handler = {
            let tools = self.tools.lock().await;
            tools.get(name).cloned().ok_or_else(|| anyhow::anyhow!("tool not registered: {name}"))?
        };
        let raw = handler(serde_json::to_value(args)?).await?;
        Ok(serde_json::from_value(raw)?)
    }

    pub async fn upload(&self, bytes: &[u8], content_type: &str) -> Result<BlobRef> {
        use sha2::Digest;
        let mut h = sha2::Sha256::new();
        h.update(bytes);
        let sha = hex::encode(h.finalize());
        Ok(BlobRef {
            uri: format!("arcp-blob://{sha}"),
            content_type: content_type.into(),
            byte_size: bytes.len() as u64,
            sha256: sha,
        })
    }

    pub async fn load_state<T: DeserializeOwned>(&self) -> Result<Option<T>> {
        let s = self.state.lock().await;
        match s.get("state") {
            Some(bytes) => Ok(Some(serde_json::from_slice(bytes)?)),
            None => Ok(None),
        }
    }

    pub async fn save_state<T: Serialize>(&self, state: &T) -> Result<()> {
        let bytes = serde_json::to_vec(state)?;
        self.state.lock().await.insert("state".into(), bytes);
        Ok(())
    }

    pub async fn budget_remaining(&self) -> Result<Budget> {
        Ok(self.budget.lock().await.clone())
    }

    pub async fn register_tool<H, Fut>(&self, name: &str, handler: H)
    where
        H: Fn(serde_json::Value) -> Fut + Send + Sync + 'static,
        Fut: Future<Output = Result<serde_json::Value>> + Send + 'static,
    {
        let wrapped: ToolHandler = Arc::new(move |v| Box::pin(handler(v)));
        self.tools.lock().await.insert(name.into(), wrapped);
    }
}

pub struct Runtime {
    pub host: String,
    pub port: u16,
    pub path: String,
    pub auth_token: String,
}

#[derive(Default)]
pub struct RuntimeBuilder {
    host: Option<String>,
    port: Option<u16>,
    path: Option<String>,
    auth_token: Option<String>,
}

impl Runtime { pub fn builder() -> RuntimeBuilder { RuntimeBuilder::default() } }

impl RuntimeBuilder {
    pub fn listen(mut self, host: impl Into<String>) -> Self { self.host = Some(host.into()); self }
    pub fn port(mut self, p: u16) -> Self { self.port = Some(p); self }
    pub fn path(mut self, p: impl Into<String>) -> Self { self.path = Some(p.into()); self }
    pub fn auth_token(mut self, t: impl Into<String>) -> Self { self.auth_token = Some(t.into()); self }
    pub fn store<S: JobStore + 'static>(self, _s: S) -> Self { self }
    pub fn build(self) -> Runtime {
        Runtime {
            host: self.host.unwrap_or_else(|| "0.0.0.0".into()),
            port: self.port.unwrap_or(8080),
            path: self.path.unwrap_or_else(|| "/arcp".into()),
            auth_token: self.auth_token.unwrap_or_default(),
        }
    }
}

impl Runtime {
    pub fn register_agent(&self, _name: &str) {
        // In the real SDK this would take a function; the stub doesn't
        // actually drive the wire. The runtime crate calls the agent directly.
    }
    pub async fn serve(self) -> Result<()> {
        tracing::info!("arcp-stubs Runtime::serve placeholder bound at {}:{}{}", self.host, self.port, self.path);
        // Park the task forever so the runtime binary stays alive.
        std::future::pending::<()>().await;
        Ok(())
    }
}
