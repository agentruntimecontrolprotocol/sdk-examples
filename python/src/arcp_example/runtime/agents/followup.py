"""``transient.followup`` agent.

Delegated when a triage verdict's ``score`` clears the threshold. Fetches
historical photometry, renders thumbnails, asks the LLM for a short
observer's note, and emits the resulting markdown + PNGs as artifacts.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from arcp_example._stubs import TriageContext, register_agent
from arcp_example._stubs.messages import ArtifactRef, Metric, Progress, Status, Thought


def build_note_prompt(
    alert: dict[str, Any],
    verdict: dict[str, Any],
    lc: dict[str, Any],
    thumb_paths: list[str],
) -> str:
    return (
        "You are an astronomer on duty. Draft a 4-6 sentence observer's note "
        "for a transient candidate. Use markdown. Reference the host (if "
        "any), the verdict, and recommended follow-up.\n\n"
        f"Alert id: {alert.get('candid')}\n"
        f"Object id: {alert.get('objectId')}\n"
        f"Position: ({alert['ra']:.4f}, {alert['dec']:.4f})\n"
        f"Verdict: {verdict.get('class')} (score={verdict.get('score'):.2f})\n"
        f"Reason from triage: {verdict.get('reasoning')}\n"
        f"Light-curve points: {lc.get('n_points')}\n"
        f"Thumbnail file(s): {len(thumb_paths)}\n"
    )


@register_agent("transient.followup")
async def followup(ctx: TriageContext, payload: dict[str, Any]) -> dict[str, Any]:
    alert = payload["alert"]
    verdict = payload["verdict"]

    await ctx.emit(Status(phase="fetching_lightcurve"))
    await ctx.emit(Progress(current=1, total=4, units="stages"))
    lc = await ctx.tool_call(
        "lightcurve.fetch",
        {"oid": alert.get("objectId", alert.get("candid", "?")), "days": 90},
    )

    await ctx.emit(Status(phase="rendering_thumbnails"))
    await ctx.emit(Progress(current=2, total=4, units="stages"))
    thumb = await ctx.tool_call(
        "thumbnail.render", {"alert_id": str(alert.get("candid", "unknown"))}
    )

    await ctx.emit(Status(phase="composing_note"))
    await ctx.emit(Progress(current=3, total=4, units="stages"))
    prompt = build_note_prompt(alert, verdict, lc, thumb["paths"])
    note = await ctx.inference(
        prompt=prompt,
        opts={"model": "tier-fast/qwen2.5-1.5b", "max_tokens": 400},
    )

    await ctx.emit(Metric(name="cost.inference", value=note.usage.usd, unit="USD"))
    await ctx.emit(Thought(text="Composed observer's note."))

    # Write the markdown file through the obs_note tool so the lease grant
    # for `obs_note.write` actually gets exercised.
    note_write = await ctx.tool_call(
        "obs_note.write",
        {"alert_id": str(alert.get("candid", "unknown")), "text": note.text},
    )

    note_ref = await ctx.upload(note.text.encode("utf-8"), "text/markdown")
    await ctx.emit(
        ArtifactRef(
            uri=note_ref.uri,
            content_type="text/markdown",
            byte_size=note_ref.byte_size,
        )
    )

    for path in thumb["paths"]:
        data = Path(path).read_bytes()
        ref = await ctx.upload(data, "image/png")
        await ctx.emit(
            ArtifactRef(uri=ref.uri, content_type="image/png", byte_size=ref.byte_size)
        )

    await ctx.emit(Progress(current=4, total=4, units="stages"))
    await ctx.emit(Status(phase="complete"))

    return {
        "note_ref": note_ref.uri,
        "note_path": note_write["path"],
        "alert_id": alert.get("candid"),
        "n_thumbnails": len(thumb["paths"]),
        "verdict_class": verdict.get("class"),
    }
