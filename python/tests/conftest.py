"""Shared test fixtures + fake JobContext."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from typing import Any

import pytest

# Make the in-source package importable without installing.
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# Force the catalog + artifact dirs into a temp location for the whole
# test session so we don't litter the repo.
_TMP = Path(tempfile.mkdtemp(prefix="arcp-example-tests-"))
os.environ.setdefault("LOCAL_CATALOG_DIR", str(_TMP / "catalogs"))
os.environ.setdefault("ARTIFACT_DIR", str(_TMP / "night_reports"))
os.environ.setdefault("ALERT_CORPUS_DIR", str(ROOT / "alerts"))

# Import the bundled tools package so its module-level
# `install_default_tools()` populates the shared ToolRegistry. Without
# this, tests that exercise the triage / followup agents directly never
# trigger the registration side effect and tool lookups raise KeyError.
import arcp_example.runtime.tools  # noqa: E402, F401


class FakeJob:
    """Drop-in shim for `arcp.runtime.Job` used inside FakeRawContext."""

    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    async def emit_event(self, kind: str, body: dict[str, Any]) -> None:
        self.events.append((kind, body))


class FakeRawContext:
    """Mimics the subset of `arcp.runtime.JobContext` the wrappers touch.

    Records every emitted event so tests can assert on the stream.
    """

    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.job = FakeJob()

    # event-kind emitters --------------------------------------------------
    async def log(self, level: str, message: str, attributes=None) -> None:
        self.events.append(("log", {"level": level, "message": message}))

    async def thought(self, text: str) -> None:
        self.events.append(("thought", {"text": text}))

    async def status(self, phase: str, message=None) -> None:
        body: dict[str, Any] = {"phase": phase}
        if message is not None:
            body["message"] = message
        self.events.append(("status", body))

    async def metric(self, body: dict[str, Any]) -> None:
        self.events.append(("metric", dict(body)))

    async def progress(self, current, *, total=None, units=None, message=None) -> None:
        body: dict[str, Any] = {"current": current}
        if total is not None:
            body["total"] = total
        if units is not None:
            body["units"] = units
        if message is not None:
            body["message"] = message
        self.events.append(("progress", body))

    async def tool_call(self, body: dict[str, Any]) -> None:
        self.events.append(("tool_call", dict(body)))

    async def tool_result(self, body: dict[str, Any]) -> None:
        self.events.append(("tool_result", dict(body)))


@pytest.fixture
def fake_raw_ctx() -> FakeRawContext:
    return FakeRawContext()


@pytest.fixture
def alerts_dir() -> Path:
    return ROOT / "alerts"
