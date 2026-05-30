"""Agent + tool registry + JobContext wrapper.

The wrappers here are deliberately tiny: each method is one or two
``ctx.<emit>(...)`` calls plus a hop into an in-process Python registry.
Nothing here is load-bearing protocol logic — that all lives in the real
SDK. This file exists only because the PROMPT API names differ from the
shipping SDK names.
"""

# TODO: replace with real SDK API when published
from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

# ---- agent registry ---------------------------------------------------------

AgentFn = Callable[["TriageContext", Any], Awaitable[Any]]

_AGENTS: dict[str, AgentFn] = {}


def register_agent(name: str) -> Callable[[AgentFn], AgentFn]:
    """Decorator: ``@register_agent("transient.triage")``.

    Records the agent in a process-local table; the runtime entrypoint
    iterates the table and binds each entry to the real
    ``ARCPRuntime.register_agent`` once the runtime is constructed.
    """

    def deco(fn: AgentFn) -> AgentFn:
        _AGENTS[name] = fn
        return fn

    return deco


def registered_agents() -> dict[str, AgentFn]:
    """Snapshot of all `@register_agent`-decorated callables."""
    return dict(_AGENTS)


# ---- tool registry ----------------------------------------------------------


@dataclass
class ToolRegistry:
    """Process-local map of tool name -> async callable.

    Triage and followup share the same registry; the runtime mounts every
    builtin tool at startup. A ``TriageContext`` looks up tools here on
    every ``ctx.tool_call(...)``.
    """

    _tools: dict[str, Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]] = field(
        default_factory=dict
    )

    def register(
        self,
        name: str,
        fn: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]],
    ) -> None:
        self._tools[name] = fn

    def get(self, name: str) -> Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]:
        if name not in self._tools:
            raise KeyError(f"tool not registered: {name}")
        return self._tools[name]

    def names(self) -> tuple[str, ...]:
        return tuple(self._tools)


# Shared default registry used by the bundled agents.
tools = ToolRegistry()


# ---- inference --------------------------------------------------------------


@dataclass
class _Usage:
    usd: float = 0.0


@dataclass
class InferenceResult:
    """Return value of ``ctx.inference(...)``.

    Mirrors the shape the PROMPT references: ``.parsed`` (dict, when a
    response_format/schema was supplied) and ``.text`` (raw string)
    alongside a ``.usage`` accounting object.
    """

    text: str
    parsed: dict[str, Any] | None
    usage: _Usage


InferenceFn = Callable[[str, dict[str, Any]], Awaitable[InferenceResult]]


# ---- upload (artifact) ------------------------------------------------------


@dataclass
class _ArtifactRef:
    uri: str
    byte_size: int


# ---- delegate ---------------------------------------------------------------


@dataclass
class _DelegateHandle:
    """Return value of ``ctx.delegate(...)``.

    The real SDK will give back something richer (a JobHandle from the
    runtime's internal client). For the demo we only need the child
    job_id; the parent's verdict embeds it for the dashboard.
    """

    job_id: str
    result: dict[str, Any] | None = None


# ---- the wrapped JobContext -------------------------------------------------


@dataclass
class TriageContext:
    """Thin facade over the real ``arcp.runtime.JobContext``.

    Provides PROMPT-style helpers (``tool_call(name, args)``,
    ``inference``, ``delegate``, ``upload``, ``emit(...)``) on top of the
    raw event-emit surface. The real ``JobContext`` is exposed as
    ``self.raw`` for code that wants the unwrapped API.
    """

    raw: Any  # real arcp.runtime.JobContext (or a test double)
    tools: ToolRegistry
    inference_fn: InferenceFn
    delegate_fn: Callable[[str, dict[str, Any], dict[str, Any]], Awaitable[_DelegateHandle]]
    artifact_sink: Callable[[bytes, str], Awaitable[_ArtifactRef]] | None = None

    # ---- emits ----------------------------------------------------------
    async def emit(self, event: Any) -> None:
        """Dispatch a value-typed event (Status/Thought/Metric/...).

        Each event class carries a ``_kind`` class attribute and a
        ``body()`` method; see :mod:`arcp_example._stubs.messages`.
        """
        kind = getattr(event, "_kind")
        body = event.body()
        if kind == "metric":
            await self.raw.metric(body)
        elif kind == "progress":
            await self.raw.progress(
                current=body.get("current", 0),
                total=body.get("total"),
                units=body.get("units"),
                message=body.get("message"),
            )
        elif kind == "thought":
            await self.raw.thought(body["text"])
        elif kind == "status":
            await self.raw.status(body["phase"], body.get("message"))
        elif kind == "log":
            await self.raw.log(body.get("level", "info"), body.get("message", ""))
        elif kind == "artifact_ref":
            # The real SDK emits this through `tool_result` / a dedicated
            # event API; for the example we just write the raw event.
            await self.raw.job.emit_event("artifact_ref", body)
        else:  # pragma: no cover - defensive
            await self.raw.job.emit_event(kind, body)

    # ---- tool dispatch --------------------------------------------------
    async def tool_call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Invoke a registered tool, emitting tool_call/tool_result events."""
        call_id = uuid.uuid4().hex[:12]
        await self.raw.tool_call(
            {"id": call_id, "tool": name, "input": args}
        )
        fn = self.tools.get(name)
        result = await fn(args)
        await self.raw.tool_result(
            {"id": call_id, "tool": name, "output": result}
        )
        return result

    # ---- inference ------------------------------------------------------
    async def inference(self, *, prompt: str, opts: dict[str, Any]) -> InferenceResult:
        return await self.inference_fn(prompt, opts)

    # ---- delegate -------------------------------------------------------
    async def delegate(
        self,
        agent: str,
        *,
        input: dict[str, Any],
        lease: dict[str, list[str]],
    ) -> _DelegateHandle:
        return await self.delegate_fn(agent, input, lease)

    # ---- artifact upload ------------------------------------------------
    async def upload(self, data: bytes, content_type: str) -> _ArtifactRef:
        if self.artifact_sink is None:
            # Fallback: synthesise a data: URI so the demo still works
            # when no upload backend is configured.
            return _ArtifactRef(
                uri=f"mem://{uuid.uuid4().hex}", byte_size=len(data)
            )
        return await self.artifact_sink(data, content_type)
