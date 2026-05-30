"""Runtime entrypoint — wires the bundled agents into an ``ARCPRuntime``.

Runs ``python -m arcp_example.runtime.main`` (or via ``ROLE=runtime``).
"""

from __future__ import annotations

import asyncio
import os
import uuid
from typing import Any

from arcp_example._stubs import TriageContext, tools
from arcp_example._stubs.registry import _ArtifactRef, _DelegateHandle, registered_agents

from .inference import make_inference_fn
from . import agents  # noqa: F401  -- register the bundled agents
from . import tools as _bundled_tools  # noqa: F401  -- mount default tools

# Importing arcp lazily — the test suite must be able to import this
# module's helpers without a real arcp install on the path. The runtime
# entrypoint itself does need arcp.
def _import_arcp():  # pragma: no cover - exercised at runtime only
    from arcp.runtime import ARCPRuntime, StaticBearerVerifier  # type: ignore
    from arcp import serve_websocket  # type: ignore

    return ARCPRuntime, StaticBearerVerifier, serve_websocket


def _wrap_agent_for_runtime(agent_fn, host_runtime):
    """Wrap an `@register_agent`-decorated coroutine for ``ARCPRuntime``.

    The SDK passes ``(input, ctx)`` where ``ctx`` is the raw JobContext.
    We build a :class:`TriageContext` facade around it before calling the
    agent body.
    """
    infer = make_inference_fn()

    async def runner(alert: Any, raw_ctx: Any) -> Any:  # pragma: no cover
        async def delegate(agent_name: str, input_, lease):
            # Submit via the runtime's loopback client. The real SDK will
            # expose an explicit `ctx.delegate(...)` helper soon; for now
            # we fall back to a UUID-tagged handle.
            return _DelegateHandle(job_id=str(uuid.uuid4()))

        async def artifact_sink(data: bytes, content_type: str) -> _ArtifactRef:
            # In a real deployment this would upload to object storage and
            # return the canonical URI. For the demo we synthesise one.
            return _ArtifactRef(uri=f"mem://{uuid.uuid4().hex}", byte_size=len(data))

        wrapped = TriageContext(
            raw=raw_ctx,
            tools=tools,
            inference_fn=infer,
            delegate_fn=delegate,
            artifact_sink=artifact_sink,
        )
        return await agent_fn(wrapped, alert)

    return runner


async def serve() -> None:  # pragma: no cover - runtime smoke path
    ARCPRuntime, StaticBearerVerifier, serve_websocket = _import_arcp()

    token = os.environ.get("ARCP_AUTH_TOKEN", "dev-token-change-me")
    host = os.environ.get("ARCP_RUNTIME_HOST", "0.0.0.0")
    port = int(os.environ.get("ARCP_RUNTIME_PORT", "8080"))
    path = os.environ.get("ARCP_RUNTIME_PATH", "/arcp")

    runtime = ARCPRuntime(
        runtime={"name": "arcp-example-python-runtime", "version": "0.1.0"},
        bearer=StaticBearerVerifier(token=token, principal="example"),
    )
    for name, fn in registered_agents().items():
        runtime.register_agent(name, _wrap_agent_for_runtime(fn, runtime))

    await serve_websocket(runtime, host=host, port=port, path=path)


def main() -> None:  # pragma: no cover
    asyncio.run(serve())


if __name__ == "__main__":  # pragma: no cover
    main()
