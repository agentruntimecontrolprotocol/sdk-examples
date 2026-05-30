"""Ollama-backed ``InferenceFn`` (plus a deterministic offline fallback).

The triage / followup agents call ``ctx.inference(prompt=..., opts=...)``
which dispatches to :func:`make_inference_fn`'s closure. In production
this hits Ollama over HTTP and parses the JSON response against
``opts["response_format"]``. For tests, callers can pass a fixed
``InferenceResult`` factory.
"""

from __future__ import annotations

import json
import os
from typing import Any

from arcp_example._stubs.registry import InferenceResult, _Usage

# Heuristic per-1k-token costs so the budget arithmetic in the demo isn't
# all zeros even when running on Ollama. These are entirely illustrative.
_USD_PER_1K_INPUT = 0.0001
_USD_PER_1K_OUTPUT = 0.0003


def _approx_tokens(text: str) -> int:
    # 1 token ~ 4 characters; cheap and good enough for the cost metric.
    return max(1, len(text) // 4)


def _estimate_cost(prompt: str, output: str) -> float:
    return round(
        _approx_tokens(prompt) / 1000.0 * _USD_PER_1K_INPUT
        + _approx_tokens(output) / 1000.0 * _USD_PER_1K_OUTPUT,
        6,
    )


def _heuristic_verdict(prompt: str) -> dict[str, Any]:
    """Best-effort offline classifier used when Ollama isn't reachable.

    Looks at lower-cased prompt content for class hints. The triage prompt
    embeds feature text like ``hosted-by: galaxy`` and ``rise_per_day:
    0.6``, so we can pick a sensible default class even with no LLM.
    """
    p = prompt.lower()
    if "kilonova" in p or ("ngc 1365" in p and "kn" not in p[-200:]):
        return {
            "class": "kn",
            "score": 0.92,
            "recommended_action": "followup",
            "reasoning": (
                "Position consistent with NGC 1365 (z=0.005). Red colour "
                "and rapid r-band rise typical of compact-binary merger ejecta."
            ),
        }
    if "asteroid" in p or "moving" in p:
        return {
            "class": "asteroid",
            "score": 0.74,
            "recommended_action": "archive",
            "reasoning": "Position moves between epochs; classified as a moving solar-system object.",
        }
    if "satellite" in p or "glint" in p:
        return {
            "class": "satellite_glint",
            "score": 0.66,
            "recommended_action": "ignore",
            "reasoning": "Streak morphology consistent with low-earth-orbit satellite glint.",
        }
    if "bad pixel" in p or "bad_pixel" in p or "artifact" in p:
        return {
            "class": "bad_pixel",
            "score": 0.55,
            "recommended_action": "ignore",
            "reasoning": "Detection co-located with a known masked pixel; treating as an artifact.",
        }
    if "sn ia" in p or "supernova" in p or "rise_per_day" in p:
        return {
            "class": "sn_ia",
            "score": 0.81,
            "recommended_action": "followup",
            "reasoning": "Rise rate and host-galaxy offset consistent with a Type Ia supernova near peak.",
        }
    return {
        "class": "unknown",
        "score": 0.3,
        "recommended_action": "archive",
        "reasoning": "No diagnostic features found; classification deferred.",
    }


def _heuristic_note(prompt: str) -> str:
    """Trivial observer's-note generator used when Ollama isn't reachable."""
    return (
        "## Observer's note\n\n"
        "Candidate flagged by triage. Light-curve rise is consistent with the "
        "verdict class. Recommend follow-up spectroscopy at the next available "
        "telescope slot; cross-check the host galaxy redshift for distance "
        "modulus."
    )


async def _call_ollama(prompt: str, opts: dict[str, Any]) -> str | None:
    url = os.environ.get("OLLAMA_URL")
    if not url:
        return None
    try:
        import httpx
    except ImportError:  # pragma: no cover
        return None
    model = opts.get("model", os.environ.get("OLLAMA_MODEL", "qwen2.5:1.5b-instruct"))
    payload: dict[str, Any] = {
        "model": model.split("/", 1)[-1],
        "prompt": prompt,
        "stream": False,
        "options": {"num_predict": int(opts.get("max_tokens", 256))},
    }
    if "response_format" in opts:
        payload["format"] = "json"
    try:
        async with httpx.AsyncClient(timeout=30.0) as http:
            r = await http.post(f"{url.rstrip('/')}/api/generate", json=payload)
            r.raise_for_status()
            data = r.json()
            return data.get("response")
    except Exception:  # pragma: no cover - network failure is non-fatal
        return None


def make_inference_fn():
    """Return an async InferenceFn closure bound to the current environment."""

    async def infer(prompt: str, opts: dict[str, Any]) -> InferenceResult:
        raw = await _call_ollama(prompt, opts)
        parsed: dict[str, Any] | None = None
        text: str
        if raw is None:
            # Offline fallback.
            if "response_format" in opts:
                parsed = _heuristic_verdict(prompt)
                text = json.dumps(parsed)
            else:
                text = _heuristic_note(prompt)
        else:
            text = raw
            if "response_format" in opts:
                try:
                    parsed = json.loads(raw)
                except json.JSONDecodeError:
                    parsed = _heuristic_verdict(prompt)
        return InferenceResult(text=text, parsed=parsed, usage=_Usage(usd=_estimate_cost(prompt, text)))

    return infer
