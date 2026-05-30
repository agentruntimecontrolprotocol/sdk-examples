"""Triage agent produces the expected verdict shape with a stubbed LLM."""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path

from arcp_example._stubs import TriageContext, tools
from arcp_example._stubs.registry import InferenceResult, _DelegateHandle, _Usage
from arcp_example.runtime.agents.triage import triage
from arcp_example.runtime.schemas import validate_verdict


def _kn_alert() -> dict:
    return json.loads(
        (Path(__file__).resolve().parents[1] / "alerts" / "kn_001.json").read_text()
    )[0]


def _stub_infer(verdict: dict):
    async def infer(prompt: str, opts: dict):
        return InferenceResult(text=json.dumps(verdict), parsed=verdict, usage=_Usage(usd=0.00012))

    return infer


def test_triage_kilonova_returns_followup_verdict(fake_raw_ctx):
    stubbed_verdict = {
        "class": "kn",
        "score": 0.92,
        "recommended_action": "followup",
        "reasoning": "Position consistent with NGC 1365; rapid r-band rise.",
    }
    delegated: list[tuple[str, dict, dict]] = []

    async def delegate(agent: str, input_: dict, lease: dict) -> _DelegateHandle:
        delegated.append((agent, input_, lease))
        return _DelegateHandle(job_id="job-child-" + uuid.uuid4().hex[:6])

    ctx = TriageContext(
        raw=fake_raw_ctx,
        tools=tools,
        inference_fn=_stub_infer(stubbed_verdict),
        delegate_fn=delegate,
    )
    verdict = asyncio.run(triage(ctx, _kn_alert()))
    assert validate_verdict(verdict) == []
    assert verdict["class"] == "kn"
    assert verdict["score"] == 0.92
    assert verdict["recommended_action"] == "followup"
    assert "followup_job_id" in verdict
    assert delegated and delegated[0][0] == "transient.followup"

    kinds = [k for k, _ in fake_raw_ctx.events]
    assert "status" in kinds
    assert "metric" in kinds
    assert "thought" in kinds
    assert "progress" in kinds
    assert "tool_call" in kinds and "tool_result" in kinds


def test_triage_low_score_does_not_delegate(fake_raw_ctx):
    stubbed_verdict = {
        "class": "asteroid",
        "score": 0.4,
        "recommended_action": "archive",
        "reasoning": "Motion between epochs; treating as moving SSO.",
    }
    delegated: list = []

    async def delegate(*a, **k):
        delegated.append(a)
        return _DelegateHandle(job_id="never")

    ctx = TriageContext(
        raw=fake_raw_ctx,
        tools=tools,
        inference_fn=_stub_infer(stubbed_verdict),
        delegate_fn=delegate,
    )
    verdict = asyncio.run(triage(ctx, _kn_alert()))
    assert "followup_job_id" not in verdict
    assert delegated == []
