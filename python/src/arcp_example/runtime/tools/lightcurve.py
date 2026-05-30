"""``lightcurve.fetch`` tool — mock per-object photometry.

Reads bundled per-object JSON files under ``alerts/lightcurves/``. If a
lightcurve file is missing, returns a synthesised one based on the
object id (so the demo never deadlocks on missing data).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any


def _alerts_dir() -> Path:
    raw = os.environ.get("ALERT_CORPUS_DIR")
    if raw:
        return Path(raw)
    return Path(__file__).resolve().parents[3].parent / "alerts"


def _synthetic_lc(oid: str, days: int) -> list[dict[str, Any]]:
    """Deterministic per-oid placeholder light curve."""
    seed = int(hashlib.sha256(oid.encode()).hexdigest()[:8], 16)
    base_mag = 17.0 + (seed % 50) / 25.0  # 17.0 - 19.0
    period = 5.0 + (seed % 20)
    return [
        {
            "mjd": 59000.0 + i,
            "filter": "r" if i % 2 == 0 else "g",
            "mag": round(base_mag + 0.3 * math.sin(2.0 * math.pi * i / period), 3),
            "magerr": 0.05,
        }
        for i in range(days)
    ]


async def lightcurve_fetch(args: dict[str, Any]) -> dict[str, Any]:
    oid = str(args["oid"])
    days = int(args.get("days", 90))
    path = _alerts_dir() / "lightcurves" / f"{oid}.json"
    if path.exists():
        try:
            points = json.loads(path.read_text())
            if isinstance(points, list):
                points = points[-days:]
            else:
                points = _synthetic_lc(oid, days)
        except (OSError, json.JSONDecodeError):
            points = _synthetic_lc(oid, days)
    else:
        points = _synthetic_lc(oid, days)
    return {"oid": oid, "n_points": len(points), "points": points}
