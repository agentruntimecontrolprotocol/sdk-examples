"""Tiny analyzer-pool sidecar.

POSTs to /analyze with {tool, source, sha256, opts}. Runs Slither or Mythril
in-process via their CLIs against the supplied source, then maps detector
output to the ARCP `AnalyzerHit` shape. Caches by (tool, sha256).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from flask import Flask, jsonify, request

app = Flask(__name__)

CACHE_DIR = Path(os.environ.get("ANALYZER_CACHE_DIR", "/cache/analyzers"))
CACHE_DIR.mkdir(parents=True, exist_ok=True)

SEVERITY_MAP = {
    "High": "HIGH",
    "Medium": "MEDIUM",
    "Low": "LOW",
    "Informational": "INFO",
}


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _cache_path(tool: str, sha: str) -> Path:
    return CACHE_DIR / f"{tool}.{sha}.json"


def _run_slither(detector: str, source: str) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "Contract.sol"
        path.write_text(source)
        out_path = Path(tmp) / "out.json"
        cmd = [
            "slither", str(path),
            "--detect", detector,
            "--json", str(out_path),
        ]
        try:
            subprocess.run(cmd, capture_output=True, timeout=120, check=False)
        except FileNotFoundError:
            return {"hits": []}
        if not out_path.exists():
            return {"hits": []}
        data = json.loads(out_path.read_text())
        hits = []
        for d in data.get("results", {}).get("detectors", []):
            for el in d.get("elements", []):
                ln = el.get("source_mapping", {}).get("lines", [0])[0]
                hits.append({
                    "analyzer": "slither",
                    "detector": d.get("check", detector),
                    "message": d.get("description", "").strip(),
                    "severity": SEVERITY_MAP.get(d.get("impact"), "LOW"),
                    "file": el.get("source_mapping", {}).get("filename_relative", "Contract.sol"),
                    "line": ln,
                    "snippet": el.get("name", ""),
                })
        return {"hits": hits}


def _run_mythril(source: str) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "Contract.sol"
        path.write_text(source)
        try:
            res = subprocess.run(
                ["myth", "analyze", str(path), "-o", "json"],
                capture_output=True, timeout=180, check=False, text=True,
            )
        except FileNotFoundError:
            return {"hits": []}
        try:
            data = json.loads(res.stdout)
        except json.JSONDecodeError:
            return {"hits": []}
        hits = []
        for iss in data.get("issues", []):
            hits.append({
                "analyzer": "mythril",
                "detector": iss.get("title", "mythril-issue"),
                "message": iss.get("description", ""),
                "severity": SEVERITY_MAP.get(iss.get("severity"), "LOW"),
                "file": iss.get("filename", "Contract.sol"),
                "line": iss.get("lineno", 0),
                "snippet": iss.get("code", ""),
            })
        return {"hits": hits}


SLITHER_DETECTORS = {
    "slither.reentrancy": "reentrancy-eth",
    "slither.integer-overflow": "integer-overflow",
    "slither.unchecked-external-call": "unchecked-lowlevel",
    "slither.access-control": "suicidal,arbitrary-send",
    "slither.front-running": "events-access",
    "slither.tx-origin": "tx-origin",
    "slither.uninitialized-storage": "uninitialized-storage",
}


@app.post("/analyze")
def analyze():
    payload = request.get_json(force=True)
    tool = payload["tool"]
    source = payload["source"]
    sha = payload.get("sha256") or _sha(source)
    cached = _cache_path(tool, sha)
    if cached.exists():
        return jsonify(json.loads(cached.read_text()))

    if tool in SLITHER_DETECTORS:
        result = _run_slither(SLITHER_DETECTORS[tool], source)
    elif tool == "mythril.simple":
        result = _run_mythril(source)
    else:
        result = {"hits": []}

    cached.write_text(json.dumps(result))
    return jsonify(result)


@app.get("/health")
def health():
    return {"ok": True}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 9300)))
