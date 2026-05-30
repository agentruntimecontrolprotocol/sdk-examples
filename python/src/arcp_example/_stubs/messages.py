"""Value-typed event classes referenced by the PROMPT.

The real SDK exposes the same data as dict-shaped bodies threaded through
``JobContext.metric(...)``, ``ctx.thought(...)``, etc. The PROMPT spells
those calls as ``ctx.emit(Thought(text=...))`` — these classes keep the
agent code reading like the spec.
"""

# TODO: replace with real SDK API when published
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class Status:
    phase: str
    message: str | None = None
    _kind = "status"

    def body(self) -> dict[str, Any]:
        out: dict[str, Any] = {"phase": self.phase}
        if self.message is not None:
            out["message"] = self.message
        return out


@dataclass
class Thought:
    text: str
    _kind = "thought"

    def body(self) -> dict[str, Any]:
        return {"text": self.text}


@dataclass
class Metric:
    name: str
    value: float
    unit: str | None = None
    _kind = "metric"

    def body(self) -> dict[str, Any]:
        out: dict[str, Any] = {"name": self.name, "value": float(self.value)}
        if self.unit is not None:
            out["unit"] = self.unit
        return out


@dataclass
class Progress:
    current: int
    total: int | None = None
    units: str | None = None
    message: str | None = None
    _kind = "progress"

    def body(self) -> dict[str, Any]:
        out: dict[str, Any] = {"current": int(self.current)}
        if self.total is not None:
            out["total"] = int(self.total)
        if self.units is not None:
            out["units"] = self.units
        if self.message is not None:
            out["message"] = self.message
        return out


@dataclass
class ArtifactRef:
    uri: str
    content_type: str
    byte_size: int | None = None
    _kind = "artifact_ref"

    def body(self) -> dict[str, Any]:
        out: dict[str, Any] = {"uri": self.uri, "content_type": self.content_type}
        if self.byte_size is not None:
            out["byte_size"] = int(self.byte_size)
        return out
