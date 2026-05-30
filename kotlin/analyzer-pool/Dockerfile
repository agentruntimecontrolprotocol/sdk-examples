# syntax=docker/dockerfile:1.7
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        git curl ca-certificates build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir slither-analyzer==0.10.4 mythril==0.24.8 flask==3.0.3 \
    || pip install --no-cache-dir slither-analyzer mythril flask

# Install solc-select so Slither can pick a compiler at runtime.
RUN pip install --no-cache-dir solc-select \
    && solc-select install 0.7.6 0.8.20 \
    && solc-select use 0.8.20

WORKDIR /app
COPY pool.py /app/pool.py

ENV PORT=9300 \
    ANALYZER_CACHE_DIR=/cache/analyzers
EXPOSE 9300

HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
    CMD curl -fsS http://127.0.0.1:9300/health || exit 1

CMD ["python", "-u", "pool.py"]
