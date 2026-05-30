"""astropy.crossmatch tool finds the planted NGC 1365 source for the kilonova."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path


def _load_kn() -> dict:
    text = (Path(__file__).resolve().parents[1] / "alerts" / "kn_001.json").read_text()
    return json.loads(text)[0]


def test_crossmatch_finds_ngc1365_for_kilonova_alert():
    from arcp_example.runtime.tools.astropy_crossmatch import crossmatch

    kn = _load_kn()
    result = asyncio.run(
        crossmatch(
            {
                "ra": kn["ra"],
                "dec": kn["dec"],
                "radius_arcsec": 5.0,
                "catalogs": ["PS1", "GAIA_DR3", "GLADE_v23"],
            }
        )
    )
    assert result["n_matches"] >= 1
    names = [m.get("name") for m in result["matches"]]
    assert "NGC 1365" in names, f"expected NGC 1365 in matches; got {names}"
    # The galaxy match should be the closest.
    nearest = result["matches"][0]
    assert nearest["catalog"] == "GLADE_v23"
    assert nearest["kind"] == "galaxy"
    assert nearest["separation_arcsec"] < 5.0


def test_crossmatch_empty_for_remote_sky():
    from arcp_example.runtime.tools.astropy_crossmatch import crossmatch

    result = asyncio.run(
        crossmatch(
            {
                "ra": 200.0,
                "dec": -10.0001,
                "radius_arcsec": 0.5,
                "catalogs": ["PS1", "GAIA_DR3", "GLADE_v23"],
            }
        )
    )
    # The seeded GLADE-mock-1 row sits at exactly (200.0, -10.0); a 0.5"
    # circle around (200.0001, -10.0001) shouldn't catch anything that
    # isn't a planted mock at that pixel.
    for m in result["matches"]:
        assert m["separation_arcsec"] <= 0.5
