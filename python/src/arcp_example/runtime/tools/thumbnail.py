"""``thumbnail.render`` tool — matplotlib PNG renderer.

For the demo we draw a quick three-panel image: a noise-y "science"
patch with a synthetic Gaussian source, a noise-y "template", and the
difference. Output lands under ``$ARTIFACT_DIR/thumbs/<alert_id>.png``.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

import numpy as np

# Force a non-GUI backend before pyplot is touched.
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def _artifact_dir() -> Path:
    raw = os.environ.get("ARTIFACT_DIR")
    if raw:
        return Path(raw)
    return Path("./night_reports").resolve()


def _seeded_rng(alert_id: str) -> np.random.Generator:
    seed = int(hashlib.sha256(alert_id.encode()).hexdigest()[:8], 16)
    return np.random.default_rng(seed)


async def thumbnail_render(args: dict[str, Any]) -> dict[str, Any]:
    alert_id = str(args["alert_id"])
    out_dir = _artifact_dir() / "thumbs"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{alert_id}.png"

    rng = _seeded_rng(alert_id)
    n = 64
    template = rng.normal(loc=100.0, scale=4.0, size=(n, n))
    science = template + rng.normal(scale=4.0, size=(n, n))
    # add a Gaussian source in the center of the science image
    yy, xx = np.mgrid[0:n, 0:n]
    source = 60.0 * np.exp(-((xx - n / 2) ** 2 + (yy - n / 2) ** 2) / (2 * 2.0**2))
    science = science + source
    diff = science - template

    fig, axes = plt.subplots(1, 3, figsize=(6, 2.2), dpi=120)
    titles = ("science", "template", "difference")
    for ax, img, title in zip(axes, (science, template, diff), titles):
        ax.imshow(img, cmap="gray", origin="lower")
        ax.set_title(title, fontsize=9)
        ax.set_xticks([])
        ax.set_yticks([])
    fig.suptitle(alert_id, fontsize=9)
    fig.tight_layout()
    fig.savefig(path, format="png")
    plt.close(fig)

    return {
        "alert_id": alert_id,
        "paths": [str(path)],
        "n": 1,
    }
