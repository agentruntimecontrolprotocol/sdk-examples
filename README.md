# arcp sdk-examples

End-to-end, containerized examples for every ARCP SDK. Each subdirectory is a self-contained, configurable demo: an Ollama-backed local LLM, an ARCP runtime hosting an agent, and an ARCP client driving it.

## What this repo is for

1. **Drop-in e2e setup.** `git clone`, `cd <language>`, `make up`. You get a local LLM, an ARCP runtime, and a client wired together. No external services, no API keys.
2. **`@latest` install proof.** Every Dockerfile pulls the SDK at the latest published version from each ecosystem's package registry. If a build is red, the SDK shipped broken — not the example.

## Languages

| Language                  | Example theme                                   | Package                                         | Install                                                           |
| ------------------------- | ----------------------------------------------- | ----------------------------------------------- | ----------------------------------------------------------------- |
| [csharp](csharp/)         | ASP.NET Core background worker queue            | `Arcp`                                          | `dotnet add package Arcp`                                         |
| [fsharp](fsharp/)         | Classical cipher cryptanalysis                  | `Arcp`                                          | `dotnet add package Arcp`                                         |
| [go](go/)                 | Concurrent batch document summarizer            | `github.com/agentruntimecontrolprotocol/go-sdk` | `go get github.com/agentruntimecontrolprotocol/go-sdk@latest`     |
| [java](java/)             | Disinformation network mapping (Spring Boot + Spark) | `io.agentruntimecontrolprotocol:arcp`      | `mvn` / `gradle` (see [java/README.md](java/README.md))           |
| [kotlin](kotlin/)         | Coroutine async data pipeline                   | `dev.arcp:arcp`                                 | `gradle` (see [kotlin/README.md](kotlin/README.md))               |
| [php](php/)               | Phishing-kit teardown sandbox                   | `arcp/sdk`                                      | `composer require arcp/sdk`                                       |
| [python](python/)         | Multi-agent code reviewer (security/perf/style) | `agentruntimecontrolprotocol`                   | `pip install agentruntimecontrolprotocol`                         |
| [ruby](ruby/)             | Authorized CTF post-exploitation orchestrator (lab-only) | `arcp`                                 | `gem install arcp`                                                |
| [rust](rust/)             | High-throughput embedding pipeline              | `arcp`                                          | `cargo add arcp`                                                  |
| [swift](swift/)           | macOS async/await tool-calling agent            | `ARCP` (SwiftPM)                                | `swift package add ARCP` (see [swift/README.md](swift/README.md)) |
| [typescript](typescript/) | Darknet threat-intel crawler (lab `.onion`)     | `@agentruntimecontrolprotocol/sdk`              | `npm install @agentruntimecontrolprotocol/sdk`                    |

## Quickstart

```sh
# Pick a language
cd python

# Copy and edit configuration (optional — sensible defaults provided)
cp .env.example .env

# Bring everything up: Ollama pulls model, runtime starts, client runs
make up

# Tear down
make down
```

## How each example is wired

Three containers per example, all defined in that language's `docker-compose.yml`:

```
┌──────────────┐  ws/arcp  ┌──────────────┐  http  ┌──────────────┐
│ arcp-client  │──────────▶│ arcp-runtime │───────▶│   ollama     │
│  (your code) │           │ (hosts agent)│        │ (local LLM)  │
└──────────────┘           └──────────────┘        └──────────────┘
```

- **`ollama`** — pulls a small model on first start (default: `qwen2.5:1.5b-instruct`, ~1GB), serves OpenAI-compatible inference.
- **`arcp-runtime`** — your language's SDK runtime, hosting a registered agent function. Talks to Ollama for reasoning.
- **`arcp-client`** — your language's SDK client, submitting jobs to the runtime and consuming streamed events.

## Configurability is the point

Every example reads from `.env`. Common knobs (set across all languages):

| Variable            | Default                 | Notes                                                  |
| ------------------- | ----------------------- | ------------------------------------------------------ |
| `OLLAMA_MODEL`      | `qwen2.5:1.5b-instruct` | Try `qwen2.5:0.5b` (tiny) or `qwen3:0.6b` (reasoning). |
| `OLLAMA_URL`        | `http://ollama:11434`   | Point elsewhere to use a remote inference host.        |
| `OLLAMA_KEEP_ALIVE` | `5m`                    | How long Ollama keeps the model loaded.                |
| `ARCP_RUNTIME_HOST` | `0.0.0.0`               | Bind address inside the runtime container.             |
| `ARCP_RUNTIME_PORT` | `8080`                  | Runtime listen port.                                   |
| `ARCP_RUNTIME_PATH` | `/arcp`                 | WebSocket path.                                        |
| `ARCP_AUTH_TOKEN`   | `dev-token-change-me`   | Bearer token. **Change for non-local use.**            |
| `ARCP_SDK_VERSION`  | `latest`                | Pin a specific SDK release for reproducible builds.    |
| `ARCP_AGENT_NAME`   | varies                  | Logical name registered by the runtime.                |
| `LOG_LEVEL`         | `info`                  | `trace` / `debug` / `info` / `warn` / `error`.         |

Each language adds example-specific knobs (e.g. `REVIEW_TARGET`, `BATCH_SIZE`, `STREAM_CHUNK_SIZE`). See each `.env.example`.

## Model choices

Default is **`qwen2.5:1.5b-instruct`** — ~1GB, supports tool calling, runs on CPU at a few tokens/sec on modern laptops. Three documented alternatives:

| Model                      | Size   | Strengths                    |
| -------------------------- | ------ | ---------------------------- |
| `qwen2.5:0.5b`             | ~400MB | Fastest, weakest reasoning   |
| `qwen2.5:1.5b-instruct` ⭐ | ~1GB   | Default — balanced           |
| `qwen3:0.6b`               | ~520MB | Native thinking mode         |
| `llama3.2:1b`              | ~1.3GB | Strong instruction following |
| `phi3:mini`                | ~2.2GB | Stronger reasoning, slower   |

Override with `OLLAMA_MODEL=...` in your `.env`.

## Top-level commands

From the repo root:

```sh
make help        # List per-language targets
make verify      # docker build every language to prove @latest installs
make verify-py   # Verify a single language (also: verify-ts, verify-go, ...)
make clean       # Remove all built images and volumes
```

## Repo layout

```
sdk-examples/
├── README.md                  # this file
├── Makefile                   # top-level orchestration
├── LICENSE
├── .gitignore
├── .env.example               # canonical list of all knobs
├── shared/
│   ├── ollama-entrypoint.sh   # pulls model on first boot
│   └── docker-compose.ollama.yml
└── <language>/
    ├── Dockerfile             # alpine-based where supported
    ├── docker-compose.yml     # extends shared/docker-compose.ollama.yml
    ├── Makefile               # up/down/logs/shell/verify
    ├── README.md              # what this example demonstrates
    ├── .env.example           # language-specific knobs
    ├── .dockerignore
    ├── <build manifest>       # package.json / pyproject.toml / etc.
    └── src/
        └── .gitkeep           # your example code goes here
```

## License

MIT. See [LICENSE](LICENSE).
