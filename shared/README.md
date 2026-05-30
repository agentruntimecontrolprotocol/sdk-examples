# shared/

Files reused by every per-language example.

- `docker-compose.ollama.yml` — Ollama service definition. Each language's `docker-compose.yml` references this so the LLM container is defined in exactly one place.
- `ollama-entrypoint.sh` — Boot script that starts the Ollama server, waits for readiness, then pulls `$OLLAMA_MODEL` on first start. Subsequent starts skip the pull (model is cached in the `arcp-sdk-examples-ollama-data` volume).

Per-language compose files include this via:

```yaml
include:
  - path: ../shared/docker-compose.ollama.yml
```

Override the model per-run without editing files:

```sh
OLLAMA_MODEL=qwen3:0.6b make up
```
