#!/bin/sh
# =============================================================================
# Ollama entrypoint: start the server, then pull the configured model.
# =============================================================================
set -eu

MODEL="${OLLAMA_MODEL:-qwen2.5:1.5b-instruct}"

echo "[arcp-ollama] starting ollama server"
/bin/ollama serve &
OLLAMA_PID=$!

echo "[arcp-ollama] waiting for server to become ready"
i=0
until /bin/ollama list >/dev/null 2>&1; do
  i=$((i + 1))
  if [ "$i" -gt 60 ]; then
    echo "[arcp-ollama] server did not become ready within 60s" >&2
    exit 1
  fi
  sleep 1
done

if /bin/ollama list | awk 'NR>1 {print $1}' | grep -Fxq "$MODEL"; then
  echo "[arcp-ollama] model $MODEL already present"
else
  echo "[arcp-ollama] pulling $MODEL (one-time, cached in volume)"
  /bin/ollama pull "$MODEL"
fi

echo "[arcp-ollama] ready — serving $MODEL on :11434"
wait "$OLLAMA_PID"
