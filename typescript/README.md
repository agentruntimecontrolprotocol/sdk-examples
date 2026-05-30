# typescript — streaming chat with tool calls

A chat agent that can invoke tools mid-response. The runtime streams reserved `tool_call` and `tool_result` events to the client between LLM turns, so a UI can render the agent's intermediate thinking.

**Showcases:** token-by-token streaming, tool registration, reserved event kinds, multi-turn reasoning.

## Quickstart

```sh
cp .env.example .env
make up
```

## Configure

| Variable             | Default                                                       | Effect                                                      |
| -------------------- | ------------------------------------------------------------- | ----------------------------------------------------------- |
| `CHAT_TOOLS`         | `search,fetch,calculator`                                     | Tools registered with the agent. Add or remove any subset.  |
| `CHAT_PROMPT`        | `What is the capital of France, and what is 17 * 23?`         | What the client submits.                                    |
| `CHAT_TEMPERATURE`   | `0.7`                                                         | LLM sampling temperature.                                   |
| `CHAT_MAX_TURNS`     | `8`                                                           | Max tool-call rounds before the agent must answer.          |
| `STREAM_CHUNK_SIZE`  | `32`                                                          | Bytes per `result_chunk` event.                             |
| `OLLAMA_MODEL`       | `qwen2.5:1.5b-instruct`                                       | See top-level [README](../README.md) for alternatives.      |
| `ARCP_SDK_VERSION`   | `latest`                                                      | Pin a specific npm release for reproducible builds.         |

Swap to a reasoning-tuned model for harder prompts:

```sh
OLLAMA_MODEL=qwen3:0.6b make up
```

## Where to add code

- `src/runtime.ts` — register chat agent on `ARCPRuntime`, declare tools, run the LLM loop.
- `src/client.ts` — connect, submit prompt, render streamed events.
- `src/main.ts` — entrypoint dispatcher: read `process.env.ROLE` and call into the matching module.

`src/` currently contains only `.gitkeep`. The Dockerfile expects `tsx src/main.ts`.

## Verify install only

```sh
make verify
```
