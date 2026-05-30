"""``dustmaps.query`` tool — local SFD-style dust map (analytic).

A real implementation would call ``dustmaps.sfd``; for the offline demo
we synthesize an extinction value from a smooth analytic model that
biases higher near the galactic plane. The output shape mirrors what
SFD's E(B-V) call returns.
"""

from __future__ import annotations

import math
from typing import Any


def _ebv_at(ra: float, dec: float) -> float:
    """Toy extinction model — peaks near (ra=270, dec=-30), tapers off.

    Returns E(B-V) in magnitudes. Never negative.
    """
    # crude great-circle distance from galactic-bulge-ish point
    ra1, dec1 = math.radians(ra), math.radians(dec)
    ra2, dec2 = math.radians(270.0), math.radians(-29.0)
    cos_sep = math.sin(dec1) * math.sin(dec2) + math.cos(dec1) * math.cos(dec2) * math.cos(
        ra1 - ra2
    )
    sep_deg = math.degrees(math.acos(max(-1.0, min(1.0, cos_sep))))
    # exponential falloff with a 30 deg scale length
    return round(0.5 * math.exp(-sep_deg / 30.0) + 0.02, 4)


async def dustmap_query(args: dict[str, Any]) -> dict[str, Any]:
    ra = float(args["ra"])
    dec = float(args["dec"])
    ebv = _ebv_at(ra, dec)
    return {
        "ra": ra,
        "dec": dec,
        "ebv": ebv,
        "a_v": round(ebv * 3.1, 4),  # standard R_V = 3.1
        "source": "local-analytic",
    }
