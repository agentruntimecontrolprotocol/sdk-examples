"""Convenience wrappers around the real ARCP SDK surface.

The PROMPT.md spec uses an idealised API
(``ctx.tool_call(name, args)``, ``ctx.inference(...)``, ``ctx.delegate(...)``,
``ctx.upload(...)``, ``register_agent`` decorator, ``arcp.messages`` value
types). The published ``agentruntimecontrolprotocol`` SDK ships a slightly
lower-level surface:

* ``arcp.runtime.ARCPRuntime.register_agent(name, fn)`` (no decorator).
* ``JobContext.tool_call(body)`` / ``.tool_result(body)`` emit *events* —
  they don't actually invoke a tool.
* No first-class ``delegate`` / ``inference`` / ``upload`` helpers.

This module bridges that gap with thin wrappers so the rest of the example
reads exactly like the spec. Each wrapper is marked with a ``TODO`` so the
example tracks the upstream API as it matures.
"""

# TODO: replace with real SDK API when published
from .registry import (
    InferenceResult,
    ToolRegistry,
    TriageContext,
    register_agent,
    tools,
)

__all__ = (
    "InferenceResult",
    "ToolRegistry",
    "TriageContext",
    "register_agent",
    "tools",
)
