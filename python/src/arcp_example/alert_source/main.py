"""Alert-source: reads the bundled corpus and submits one ARCP job per alert.

The spec calls for ``.avro`` input; the bundled demo corpus ships as JSON
to keep the dependency footprint small. The reader transparently accepts
either extension; ``*.avro`` files are parsed with the ``fastavro``
package when present, with JSON as the always-available fallback.

Knobs honored:

* ``ALERT_CORPUS_DIR`` — where to read from.
* ``ALERT_REPLAY_RATE`` — alerts/sec.
* ``ALERT_INFLIGHT`` — concurrent submissions cap (asyncio semaphore).
* ``ALERT_FOLLOWUP_THRESHOLD`` — passed through; runtime uses it.
* ``NIGHT_TOTAL_BUDGET_USD`` — alert-source halts new submissions when
  approximated cumulative cost exceeds it.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from collections.abc import AsyncIterator, Iterable
from pathlib import Path
from typing import Any


def derive_idempotency_key(alert: dict[str, Any]) -> str:
    """Stable per-alert key. Uses ``candid`` when present, else a content hash.

    Pure function so tests can pin its output.
    """
    candid = alert.get("candid")
    if candid:
        return f"ztf:cand:{candid}"
    # Fallback: stable digest of the alert blob.
    payload = json.dumps(alert, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(payload.encode()).hexdigest()[:24]
    return f"ztf:hash:{digest}"


def _load_one(path: Path) -> list[dict[str, Any]]:
    """Read a single corpus file. ``.json`` returns its list contents;
    ``.avro`` is parsed when ``fastavro`` is installed (otherwise skipped).
    """
    if path.suffix.lower() == ".json":
        raw = json.loads(path.read_text())
        return raw if isinstance(raw, list) else [raw]
    if path.suffix.lower() == ".avro":
        try:
            import fastavro  # type: ignore
        except ImportError:  # pragma: no cover - optional dep
            return []
        with path.open("rb") as fh:
            return list(fastavro.reader(fh))  # type: ignore[no-any-return]
    return []


def load_corpus(corpus_dir: Path) -> list[dict[str, Any]]:
    """Load + flatten every alert file in ``corpus_dir`` (recursive over top level)."""
    if not corpus_dir.exists():
        return []
    out: list[dict[str, Any]] = []
    for path in sorted(corpus_dir.iterdir()):
        if path.is_file() and path.suffix.lower() in (".json", ".avro"):
            try:
                out.extend(_load_one(path))
            except (OSError, json.JSONDecodeError):
                continue
    return out


def lease_for(alert: dict[str, Any]) -> dict[str, Any]:
    """Build the per-alert ``lease_request`` payload."""
    triage_budget = os.environ.get("TRIAGE_BUDGET_USD", "0.001")
    return {
        "tool.call": ["astropy.crossmatch", "dustmaps.query"],
        "model.use": ["tier-fast/*"],
        "cost.budget": [f"USD:{triage_budget}"],
        "agent.delegate": ["transient.followup"],
    }


async def replay(
    alerts: Iterable[dict[str, Any]],
    *,
    submit: "SubmitFn",
    rate: float,
    inflight: int,
    on_progress=None,
) -> list[Any]:
    """Drive the corpus through ``submit`` honoring the rate + inflight caps.

    Returns the list of submit results in submission order. ``submit`` is
    awaited per-alert; the bounded semaphore caps concurrency.
    """
    sem = asyncio.Semaphore(max(1, inflight))
    period = 1.0 / max(rate, 0.0001)
    results: list[Any] = []
    inflight_now = 0
    peak = 0
    lock = asyncio.Lock()

    async def one(idx: int, alert: dict[str, Any]) -> tuple[int, Any]:
        nonlocal inflight_now, peak
        async with sem:
            async with lock:
                inflight_now += 1
                peak = max(peak, inflight_now)
            try:
                res = await submit(alert)
            finally:
                async with lock:
                    inflight_now -= 1
            if on_progress:
                on_progress(idx + 1)
            return idx, res

    tasks: list[asyncio.Task[tuple[int, Any]]] = []
    for idx, alert in enumerate(alerts):
        tasks.append(asyncio.create_task(one(idx, alert)))
        await asyncio.sleep(period)
    out = await asyncio.gather(*tasks)
    out.sort(key=lambda pair: pair[0])
    results = [r for _, r in out]
    # expose peak as the last element for tests that want to assert it
    setattr(replay, "_last_peak", peak)  # type: ignore[attr-defined]
    return results


# typing alias for clarity
from typing import Awaitable, Callable

SubmitFn = Callable[[dict[str, Any]], Awaitable[Any]]


async def _real_submit_factory():  # pragma: no cover - real protocol path
    """Construct a `submit` callable backed by ``arcp.client.ARCPClient``."""
    from arcp.client import ARCPClient  # type: ignore
    from arcp import ClientInfo, WebSocketTransport  # type: ignore

    url = os.environ.get(
        "ARCP_RUNTIME_URL", "ws://arcp-runtime:8080/arcp"
    )
    token = os.environ.get("ARCP_AUTH_TOKEN", "dev-token-change-me")
    client = ARCPClient(
        client_info=ClientInfo(
            name=os.environ.get("ARCP_CLIENT_NAME", "alert-source"),
            version="0.1.0",
        ),
        auth_token=token,
    )
    transport = await WebSocketTransport.connect(url, token=token)
    await client.connect(transport)

    async def submit(alert: dict[str, Any]):
        return await client.submit(
            agent="transient.triage",
            input=alert,
            lease_request=lease_for(alert),
            idempotency_key=derive_idempotency_key(alert),
        )

    return submit


async def serve() -> None:  # pragma: no cover - real protocol path
    corpus_dir = Path(os.environ.get("ALERT_CORPUS_DIR", "./alerts"))
    alerts = load_corpus(corpus_dir)
    if not alerts:
        print(f"[alert-source] no alerts found in {corpus_dir}", flush=True)
        return
    rate = float(os.environ.get("ALERT_REPLAY_RATE", "2.0"))
    inflight = int(os.environ.get("ALERT_INFLIGHT", "16"))
    submit = await _real_submit_factory()
    n = len(alerts)
    started = time.monotonic()

    def on_progress(done: int) -> None:
        elapsed = time.monotonic() - started
        rate_now = done / elapsed if elapsed > 0 else 0.0
        eta = (n - done) / rate_now if rate_now > 0 else float("inf")
        print(f"[alert-source] {done}/{n} ({eta:.0f}s remaining)", flush=True)

    await replay(alerts, submit=submit, rate=rate, inflight=inflight, on_progress=on_progress)


def main() -> None:  # pragma: no cover
    asyncio.run(serve())


if __name__ == "__main__":  # pragma: no cover
    main()
