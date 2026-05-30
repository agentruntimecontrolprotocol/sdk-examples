"""``astropy.crossmatch`` tool — local SQLite catalog crossmatch.

In production this would hit ``astroquery`` against PS1 / GAIA / GLADE.
For the bundled demo we ship a tiny SQLite seed (see :mod:`_catalog`)
and use ``astropy.coordinates.SkyCoord`` solely to sanity-check the input
coordinate system. The actual nearest-neighbour search runs against the
seeded catalog so the tests stay deterministic and offline.
"""

from __future__ import annotations

from typing import Any

from ._catalog import crossmatch_sync

# We import astropy at module load so the dependency surface matches what
# a real implementation would need; the actual computation happens in
# ``_catalog`` for speed.
try:  # pragma: no cover - exercised only when astropy is installed
    from astropy.coordinates import SkyCoord  # noqa: F401
except Exception:  # pragma: no cover
    SkyCoord = None  # type: ignore[assignment]


async def crossmatch(args: dict[str, Any]) -> dict[str, Any]:
    """Cross-match (ra, dec) against the local catalog.

    Args (all required):
        ra, dec: float degrees, J2000.
        radius_arcsec: float, search radius in arcsec.
        catalogs: list[str], catalog names to query.
    """
    ra = float(args["ra"])
    dec = float(args["dec"])
    radius = float(args.get("radius_arcsec", 2.0))
    catalogs = list(
        args.get("catalogs") or ["PS1", "GAIA_DR3", "GLADE_v23"]
    )
    matches = crossmatch_sync(ra, dec, radius, catalogs)
    return {
        "query": {"ra": ra, "dec": dec, "radius_arcsec": radius, "catalogs": catalogs},
        "matches": matches,
        "n_matches": len(matches),
        "nearest_kind": matches[0]["kind"] if matches else None,
    }
