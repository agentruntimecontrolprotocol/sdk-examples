"""Textual TUI dashboard for the transient-triage demo.

Panels:

* ``SkyMap`` (left): scrolling ASCII scatter of classified alerts colored by
  class. Updates on every ``job.result`` for a ``transient.triage`` agent.
* ``VerdictFeed`` (right): rolling list of recent verdicts. High-score
  candidates render bold.
* ``Budget`` (bottom): running totals — class counts + cumulative USD.

The dashboard subscribes to ``transient.*`` jobs via ``ARCPClient`` and
renders each event as it arrives. Artifacts (markdown notes / PNGs) are
mirrored to ``./night_reports/<job_id>/``.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from typing import Any

# Textual is optional at import time so the package still loads in
# environments where it isn't installed (the test suite, for example).
try:
    from textual.app import App, ComposeResult
    from textual.containers import Horizontal, Vertical
    from textual.widgets import Footer, Header, Static
except ImportError:  # pragma: no cover
    App = ComposeResult = Horizontal = Vertical = Footer = Header = Static = None  # type: ignore


CLASS_GLYPH = {
    "sn_ia": "*",
    "sn_ii": "+",
    "kn": "@",
    "tde": "T",
    "asteroid": "a",
    "variable_star": "v",
    "satellite_glint": "/",
    "bad_pixel": "x",
    "artifact": "?",
    "unknown": ".",
}


def _format_verdict_row(verdict: dict[str, Any]) -> str:
    score = verdict.get("score", 0.0)
    cls = verdict.get("class", "unknown")
    glyph = CLASS_GLYPH.get(cls, "?")
    reason = (verdict.get("reasoning") or "").splitlines()[0][:70]
    return f"[{glyph}] {cls:<16s} score={score:>4.2f}  {reason}"


def _sky_ascii(points: list[tuple[float, float, str]]) -> str:
    """Render an ASCII sky map from (ra, dec, class) tuples."""
    w, h = 60, 18
    grid = [[" "] * w for _ in range(h)]
    for ra, dec, cls in points[-200:]:
        x = int((ra / 360.0) * (w - 1))
        y = int(((90.0 - dec) / 180.0) * (h - 1))
        x = max(0, min(w - 1, x))
        y = max(0, min(h - 1, y))
        grid[y][x] = CLASS_GLYPH.get(cls, "?")
    return "\n".join("".join(row) for row in grid)


class DashboardState:
    """Pure-data view-model. Kept separate so tests can drive it without textual."""

    def __init__(self) -> None:
        self.verdicts: list[dict[str, Any]] = []
        self.points: list[tuple[float, float, str]] = []
        self.class_counts: dict[str, int] = {}
        self.cost_usd: float = 0.0
        self.processed: int = 0

    def ingest_verdict(self, alert: dict[str, Any], verdict: dict[str, Any]) -> None:
        self.verdicts.append({"alert": alert, "verdict": verdict})
        cls = verdict.get("class", "unknown")
        self.class_counts[cls] = self.class_counts.get(cls, 0) + 1
        self.points.append((float(alert.get("ra", 0.0)), float(alert.get("dec", 0.0)), cls))
        self.processed += 1

    def ingest_metric(self, body: dict[str, Any]) -> None:
        if body.get("name") == "cost.inference" and body.get("unit") == "USD":
            try:
                self.cost_usd += float(body.get("value", 0.0))
            except (TypeError, ValueError):
                pass

    def render_text(self) -> str:
        sky = _sky_ascii(self.points)
        feed = "\n".join(_format_verdict_row(v["verdict"]) for v in self.verdicts[-10:])
        counts = ", ".join(f"{k}={v}" for k, v in sorted(self.class_counts.items()))
        budget = f"verdicts: {self.processed}  cost(USD): {self.cost_usd:.4f}  classes: {counts}"
        return f"--- sky map ---\n{sky}\n\n--- verdicts ---\n{feed}\n\n--- budget ---\n{budget}\n"


# Textual app -----------------------------------------------------------------

if App is not None:  # pragma: no cover - exercised at runtime only

    class TriageDashboard(App):
        """Textual application wrapping :class:`DashboardState`."""

        TITLE = "ARCP — transient triage"

        def __init__(self) -> None:
            super().__init__()
            self.state = DashboardState()
            self._artifact_dir = Path(
                os.environ.get("ARTIFACT_DIR", "./night_reports")
            ).resolve()

        def compose(self) -> ComposeResult:  # pragma: no cover
            yield Header()
            with Vertical():
                with Horizontal():
                    yield Static("(sky)", id="sky")
                    yield Static("(feed)", id="feed")
                yield Static("(budget)", id="budget")
            yield Footer()

        def render_panels(self) -> None:  # pragma: no cover
            try:
                self.query_one("#sky", Static).update(_sky_ascii(self.state.points))
                self.query_one("#feed", Static).update(
                    "\n".join(
                        _format_verdict_row(v["verdict"]) for v in self.state.verdicts[-10:]
                    )
                )
                self.query_one("#budget", Static).update(
                    f"processed={self.state.processed}  "
                    f"cost=${self.state.cost_usd:.4f}  "
                    + ", ".join(
                        f"{k}={v}" for k, v in sorted(self.state.class_counts.items())
                    )
                )
            except Exception:
                pass


# Entrypoint ------------------------------------------------------------------

async def serve() -> None:  # pragma: no cover - real protocol path
    """Subscribe to all `transient.*` jobs and stream events into the dashboard."""
    if App is None:
        print("textual not installed; install [project.dependencies] and re-run", file=sys.stderr)
        return

    from arcp.client import ARCPClient  # type: ignore
    from arcp import ClientInfo, WebSocketTransport  # type: ignore

    url = os.environ.get("ARCP_RUNTIME_URL", "ws://arcp-runtime:8080/arcp")
    token = os.environ.get("ARCP_AUTH_TOKEN", "dev-token-change-me")
    client = ARCPClient(
        client_info=ClientInfo(
            name=os.environ.get("ARCP_CLIENT_NAME", "transient-dashboard"),
            version="0.1.0",
        ),
        auth_token=token,
    )
    transport = await WebSocketTransport.connect(url, token=token)
    await client.connect(transport)

    app = TriageDashboard()

    async def stream() -> None:
        async for env in client.subscribe(agent_glob="transient.*"):  # type: ignore[attr-defined]
            await _handle_envelope(app.state, env)
            app.render_panels()

    async with app.run_test():  # type: ignore[union-attr]
        await stream()


async def _handle_envelope(state: DashboardState, env: Any) -> None:  # pragma: no cover
    payload = getattr(env, "payload", {}) or {}
    if getattr(env, "type", "") == "job.result":
        verdict = payload.get("result") or {}
        alert = payload.get("input") or {}
        state.ingest_verdict(alert, verdict)
    elif getattr(env, "type", "") == "job.event":
        body = payload.get("body", {})
        if payload.get("kind") == "metric":
            state.ingest_metric(body)


def main() -> None:  # pragma: no cover
    asyncio.run(serve())


if __name__ == "__main__":  # pragma: no cover
    main()
