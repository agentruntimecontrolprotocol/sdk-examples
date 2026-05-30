"""Followup agent produces a non-empty markdown note and a non-empty PNG."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from arcp_example._stubs import TriageContext, tools
from arcp_example._stubs.registry import InferenceResult, _ArtifactRef, _Usage
from arcp_example.runtime.agents.followup import followup


def _stub_infer(text: str):
    async def infer(prompt: str, opts: dict):
        return InferenceResult(text=text, parsed=None, usage=_Usage(usd=0.0007))

    return infer


def test_followup_writes_note_and_thumbnail(fake_raw_ctx, tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path))
    note_md = "## Observer's note\n\nFollow-up scheduled for next dark slot."
    uploaded: list[tuple[bytes, str]] = []

    async def upload(data: bytes, content_type: str) -> _ArtifactRef:
        uploaded.append((data, content_type))
        return _ArtifactRef(uri=f"mem://{len(uploaded)}", byte_size=len(data))

    ctx = TriageContext(
        raw=fake_raw_ctx,
        tools=tools,
        inference_fn=_stub_infer(note_md),
        delegate_fn=None,  # unused
        artifact_sink=upload,
    )

    payload = {
        "alert": {"candid": "TESTCAND", "objectId": "TESTOID", "ra": 53.4, "dec": -36.1},
        "verdict": {
            "class": "kn",
            "score": 0.92,
            "recommended_action": "followup",
            "reasoning": "stub",
        },
    }
    result = asyncio.run(followup(ctx, payload))

    # Markdown note was written to disk.
    note_path = Path(result["note_path"])
    assert note_path.exists() and note_path.stat().st_size > 0
    assert note_path.read_text().startswith("## Observer's note")

    # A PNG thumbnail was emitted as an artifact.
    png_uploads = [data for data, ctype in uploaded if ctype == "image/png"]
    assert png_uploads, "expected at least one PNG upload"
    assert all(len(b) > 0 for b in png_uploads)
    # Real PNG byte signature.
    assert png_uploads[0][:8] == b"\x89PNG\r\n\x1a\n"

    # Markdown artifact too.
    md_uploads = [data for data, ctype in uploaded if ctype == "text/markdown"]
    assert md_uploads and md_uploads[0].decode("utf-8").startswith("## Observer's note")
