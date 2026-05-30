"""``obs_note.write`` tool — writes the observer's note to disk as markdown."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any


def _artifact_dir() -> Path:
    raw = os.environ.get("ARTIFACT_DIR")
    if raw:
        return Path(raw)
    return Path("./night_reports").resolve()


async def obs_note_write(args: dict[str, Any]) -> dict[str, Any]:
    alert_id = str(args["alert_id"])
    text = str(args.get("text", "")).strip()
    out_dir = _artifact_dir() / "notes"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{alert_id}.md"
    path.write_text(text + ("\n" if not text.endswith("\n") else ""))
    return {
        "alert_id": alert_id,
        "path": str(path),
        "byte_size": path.stat().st_size,
    }
