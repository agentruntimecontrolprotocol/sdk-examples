"""In-process tools exposed to the triage / followup agents.

Each tool is a tiny async function ``(args: dict) -> dict``. They are
registered on the module-level :data:`arcp_example._stubs.tools` registry
at import time.
"""

from __future__ import annotations

from arcp_example._stubs import tools as _tools

from .astropy_crossmatch import crossmatch
from .dustmap import dustmap_query
from .lightcurve import lightcurve_fetch
from .obs_note import obs_note_write
from .thumbnail import thumbnail_render


def install_default_tools() -> None:
    """Mount every bundled tool onto the shared registry.

    Idempotent — safe to call from each entrypoint.
    """
    _tools.register("astropy.crossmatch", crossmatch)
    _tools.register("dustmaps.query", dustmap_query)
    _tools.register("lightcurve.fetch", lightcurve_fetch)
    _tools.register("thumbnail.render", thumbnail_render)
    _tools.register("obs_note.write", obs_note_write)


# Auto-install on import.
install_default_tools()

__all__ = (
    "crossmatch",
    "dustmap_query",
    "install_default_tools",
    "lightcurve_fetch",
    "obs_note_write",
    "thumbnail_render",
)
