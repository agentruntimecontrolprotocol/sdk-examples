# swift — async/await tool-calling agent

An `async`/`await` agent that registers tool functions and lets the LLM call them during reasoning. The runtime streams `tool_call` / `tool_result` events to the client so an observer can watch the agent's intermediate state.

**Showcases:** Swift structured concurrency, tool registration, multi-turn tool-call loop, reserved event kinds.

## Quickstart

```sh
cp .env.example .env
make up
```

## Configure

| Variable               | Default                                | Effect                                                       |
| ---------------------- | -------------------------------------- | ------------------------------------------------------------ |
| `TOOLS_ENABLED`        | `fetch,filesystem,calculator,datetime` | Comma-separated tool functions exposed to the LLM.           |
| `TOOL_CALL_TIMEOUT_MS` | `5000`                                 | Per-tool-call timeout.                                       |
| `TOOL_MAX_ITERATIONS`  | `6`                                    | Maximum tool-call rounds before the agent must respond.      |
| `USER_QUERY`           | `What time is it, and what's 17 factorial?` | Initial question the client sends.                      |
| `OLLAMA_MODEL`         | `qwen2.5:1.5b-instruct`                | See top-level [README](../README.md) for alternatives.       |
| `ARCP_SDK_VERSION`     | `latest`                               | `.branch("main")` of the swift-sdk repo.                     |

## Note on base image

Apple does not publish Swift docker images for alpine; this example uses the official `swift:6.0-noble` toolchain and `ubuntu:noble` runtime. Image size is larger (~150MB) than the other examples but still small.

## Where to add code

- `Sources/ArcpExample/Runtime.swift` — register `tool-caller` agent with tool functions, drive the LLM loop.
- `Sources/ArcpExample/Client.swift` — connect, submit `USER_QUERY`, render streamed events.
- `Sources/ArcpExample/main.swift` — entrypoint dispatcher reading `ProcessInfo.processInfo.environment["ROLE"]`.

`src/` (mapped to `Sources/ArcpExample/` inside the container) currently contains only `.gitkeep`. The Dockerfile builds `swift build -c release` and runs the `ArcpExample` executable.

## Verify install only

```sh
make verify
```
