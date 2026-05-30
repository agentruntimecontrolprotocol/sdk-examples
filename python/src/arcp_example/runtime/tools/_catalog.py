"""Lazy access to the bundled SQLite catalog of mock astronomical sources.

The catalog is generated on first use into ``LOCAL_CATALOG_DIR`` (default
``./catalogs``) by :func:`ensure_catalog`. The on-disk schema:

    sources(catalog TEXT, source_id TEXT, ra REAL, dec REAL,
            mag REAL, kind TEXT, extra TEXT)

About 50 mock rows are seeded — a handful of PS1 stars, GAIA DR3 nearby
stars, and GLADE_v23 galaxies — crafted so the kilonova alert at the
nominal position lands inside the search radius of NGC 1365.
"""

from __future__ import annotations

import json
import math
import os
import sqlite3
from pathlib import Path
from typing import Any

CATALOG_FILENAME = "catalog.sqlite"


def _catalog_dir() -> Path:
    raw = os.environ.get("LOCAL_CATALOG_DIR")
    if raw:
        return Path(raw)
    # Default to a path relative to this package so tests and the runtime
    # find it without docker.
    return Path(__file__).resolve().parents[3].parent / "catalogs"


def catalog_path() -> Path:
    return _catalog_dir() / CATALOG_FILENAME


# ---- seeded mock catalog ----------------------------------------------------

# NGC 1365 (a real galaxy) is at roughly (53.4015, -36.1404) deg in J2000.
NGC1365 = (53.4015, -36.1404)


def _seed_rows() -> list[tuple[str, str, float, float, float, str, str]]:
    """Return ~50 mock catalog rows.

    The kilonova alert in ``alerts/kn_001.json`` is positioned within
    1 arcsec of the GLADE entry for NGC 1365 so the crossmatch tool
    deterministically finds it during tests.
    """
    rows: list[tuple[str, str, float, float, float, str, str]] = []

    # GLADE galaxies (the interesting kilonova host neighbour).
    rows.append(
        (
            "GLADE_v23",
            "GLADE-NGC1365",
            NGC1365[0],
            NGC1365[1],
            9.6,
            "galaxy",
            json.dumps({"z": 0.005, "name": "NGC 1365", "Mstar": 1.1e11}),
        )
    )
    rows.append(
        (
            "GLADE_v23",
            "GLADE-NGC0253",
            11.888,
            -25.288,
            8.0,
            "galaxy",
            json.dumps({"z": 0.0008, "name": "NGC 253"}),
        )
    )
    rows.append(
        (
            "GLADE_v23",
            "GLADE-M31",
            10.6847,
            41.2687,
            3.4,
            "galaxy",
            json.dumps({"z": -0.001, "name": "M31"}),
        )
    )
    # Pair a few more galaxies elsewhere so the asteroid / satellite alerts
    # land on empty sky.
    for i, (ra, dec) in enumerate(
        [(120.0, 20.0), (200.0, -10.0), (340.0, 5.0), (80.5, -40.2)]
    ):
        rows.append(
            (
                "GLADE_v23",
                f"GLADE-mock-{i}",
                ra,
                dec,
                12.0 + 0.3 * i,
                "galaxy",
                json.dumps({"z": 0.05 + 0.01 * i}),
            )
        )

    # PS1 stars — uniform-ish smattering, none near NGC 1365 so we don't
    # confuse the asteroid alerts. Skip the (53.4, -36.1) box on purpose.
    star_seed = [
        (15.0, -20.0, 18.2),
        (90.0, 12.5, 19.0),
        (140.0, 0.0, 17.4),
        (210.0, 35.0, 16.5),
        (260.0, -45.0, 20.1),
        (310.0, 22.0, 18.9),
        (5.5, 65.0, 15.2),
        (45.0, -2.0, 17.7),
        (175.0, -55.0, 19.6),
        (295.0, -30.0, 18.5),
    ]
    for i, (ra, dec, mag) in enumerate(star_seed):
        rows.append(
            (
                "PS1",
                f"PS1-mock-{i:03d}",
                ra,
                dec,
                mag,
                "star",
                "{}",
            )
        )

    # GAIA DR3 nearby stars — even more.
    for i in range(20):
        ra = (i * 18.0) % 360.0
        dec = -60.0 + i * 6.0
        rows.append(
            (
                "GAIA_DR3",
                f"GAIA-mock-{i:03d}",
                ra,
                dec,
                14.0 + (i % 7) * 0.5,
                "star",
                json.dumps({"parallax_mas": 1.0 + (i % 5) * 0.2}),
            )
        )

    return rows


def ensure_catalog() -> Path:
    """Create the SQLite file if it doesn't yet exist, populate, return path."""
    path = catalog_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > 0:
        return path
    conn = sqlite3.connect(path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sources (
                catalog   TEXT NOT NULL,
                source_id TEXT NOT NULL,
                ra        REAL NOT NULL,
                dec       REAL NOT NULL,
                mag       REAL,
                kind      TEXT,
                extra     TEXT,
                PRIMARY KEY (catalog, source_id)
            );
            CREATE INDEX IF NOT EXISTS sources_radec ON sources(ra, dec);
            """
        )
        conn.executemany(
            "INSERT OR REPLACE INTO sources "
            "(catalog, source_id, ra, dec, mag, kind, extra) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            _seed_rows(),
        )
        conn.commit()
    finally:
        conn.close()
    return path


def haversine_arcsec(ra_a: float, dec_a: float, ra_b: float, dec_b: float) -> float:
    """Great-circle separation between two RA/Dec coords, in arcseconds."""
    ra1 = math.radians(ra_a)
    ra2 = math.radians(ra_b)
    dec1 = math.radians(dec_a)
    dec2 = math.radians(dec_b)
    dra = ra2 - ra1
    ddec = dec2 - dec1
    a = (
        math.sin(ddec / 2.0) ** 2
        + math.cos(dec1) * math.cos(dec2) * math.sin(dra / 2.0) ** 2
    )
    c = 2.0 * math.asin(min(1.0, math.sqrt(a)))
    return math.degrees(c) * 3600.0


def crossmatch_sync(
    ra: float,
    dec: float,
    radius_arcsec: float,
    catalogs: list[str],
) -> list[dict[str, Any]]:
    """Bounded-box prefilter + great-circle filter against the SQLite catalog.

    Synchronous so the test suite and the async wrapper can both use it.
    """
    path = ensure_catalog()
    # rough bounding box in degrees; dec cap stays simple
    deg_radius = radius_arcsec / 3600.0
    ra_pad = deg_radius / max(math.cos(math.radians(dec)), 0.01)
    dec_lo, dec_hi = dec - deg_radius, dec + deg_radius
    ra_lo, ra_hi = ra - ra_pad, ra + ra_pad
    conn = sqlite3.connect(path)
    try:
        placeholders = ",".join("?" for _ in catalogs)
        rows = conn.execute(
            f"SELECT catalog, source_id, ra, dec, mag, kind, extra "
            f"FROM sources WHERE catalog IN ({placeholders}) "
            f"AND dec BETWEEN ? AND ? AND ra BETWEEN ? AND ?",
            [*catalogs, dec_lo, dec_hi, ra_lo, ra_hi],
        ).fetchall()
    finally:
        conn.close()
    matches: list[dict[str, Any]] = []
    for catalog, source_id, src_ra, src_dec, mag, kind, extra in rows:
        sep = haversine_arcsec(ra, dec, src_ra, src_dec)
        if sep <= radius_arcsec:
            try:
                extra_dict = json.loads(extra) if extra else {}
            except json.JSONDecodeError:
                extra_dict = {}
            matches.append(
                {
                    "catalog": catalog,
                    "source_id": source_id,
                    "ra": src_ra,
                    "dec": src_dec,
                    "mag": mag,
                    "kind": kind,
                    "separation_arcsec": round(sep, 3),
                    **extra_dict,
                }
            )
    matches.sort(key=lambda m: m["separation_arcsec"])
    return matches
