"""Idempotency-key stability + alert-source semaphore behaviour."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from arcp_example.alert_source.main import derive_idempotency_key, load_corpus, replay
from arcp_example.runtime.schemas import validate_verdict


def test_idempotency_key_is_stable_for_same_candid():
    a = {"candid": "2462178001312345", "ra": 53.4, "dec": -36.1}
    b = {"candid": "2462178001312345", "ra": 53.4, "dec": -36.1, "extra": "ignored"}
    assert derive_idempotency_key(a) == "ztf:cand:2462178001312345"
    assert derive_idempotency_key(a) == derive_idempotency_key(b)


def test_idempotency_key_differs_for_different_candids():
    assert derive_idempotency_key({"candid": "A"}) != derive_idempotency_key({"candid": "B"})


def test_idempotency_key_falls_back_to_content_hash():
    key = derive_idempotency_key({"ra": 1.0, "dec": 2.0})
    assert key.startswith("ztf:hash:")
    assert len(key) > len("ztf:hash:")


def test_alert_source_caps_concurrent_submissions():
    """The semaphore must keep simultaneous in-flight calls at most INFLIGHT."""

    inflight_now = 0
    peak = 0
    lock = asyncio.Lock()

    async def slow_submit(alert):
        nonlocal inflight_now, peak
        async with lock:
            inflight_now += 1
            peak = max(peak, inflight_now)
        await asyncio.sleep(0.05)
        async with lock:
            inflight_now -= 1
        return "ok"

    alerts = [{"candid": f"x{i}"} for i in range(20)]
    asyncio.run(replay(alerts, submit=slow_submit, rate=200.0, inflight=4))
    # Cap is 4 in the example's own bookkeeping; the externally-measured
    # peak should also stay at 4 (some scheduling jitter is OK, but never
    # higher).
    assert peak <= 4, f"semaphore breach: peak={peak}"


def test_corpus_loads_bundled_alerts():
    alerts = load_corpus(Path(__file__).resolve().parents[1] / "alerts")
    assert len(alerts) >= 5
    # The five named "interesting" alerts must be present.
    candids = {a["candid"] for a in alerts}
    for required in (
        "2462178001312345",  # kn
        "2462178001400001",  # sn_ia
        "2462178001500001",  # asteroid
        "2462178001600001",  # satellite glint
        "2462178001700001",  # bad pixel
    ):
        assert required in candids


def test_final_verdict_validates_against_schema():
    verdict = {
        "class": "kn",
        "score": 0.92,
        "recommended_action": "followup",
        "reasoning": "Position near NGC 1365; rapid rise.",
    }
    assert validate_verdict(verdict) == []
    # Negative: missing field.
    assert validate_verdict({"class": "kn", "score": 0.9, "recommended_action": "followup"}) != []
    # Negative: score out of range.
    assert validate_verdict({**verdict, "score": 1.4}) != []
    # Negative: bad class.
    assert validate_verdict({**verdict, "class": "neutrino"}) != []
