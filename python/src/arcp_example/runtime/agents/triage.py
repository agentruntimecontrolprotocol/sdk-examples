"""``transient.triage`` agent.

Per ZTF-style alert:

1. crossmatch (PS1 / GAIA / GLADE) + dust map
2. build a small feature vector
3. ask the LLM (JSON-schema-constrained) for ``{class, score,
   recommended_action, reasoning}``
4. if ``score >= ALERT_FOLLOWUP_THRESHOLD``: delegate ``transient.followup``

The wrapper :class:`arcp_example._stubs.TriageContext` provides the
``tool_call(name, args)`` / ``inference(...)`` / ``delegate(...)`` /
``emit(...)`` surface used here.
"""

from __future__ import annotations

import os
from typing import Any

from arcp_example._stubs import TriageContext, register_agent
from arcp_example._stubs.messages import Metric, Progress, Status, Thought

from ..schemas import ALERT_VERDICT_SCHEMA, validate_verdict


def _features_from(alert: dict[str, Any], xm: dict[str, Any], dust: dict[str, Any]) -> dict[str, Any]:
    matches = xm.get("matches", [])
    nearest = matches[0] if matches else None
    return {
        "ra": alert["ra"],
        "dec": alert["dec"],
        "filter": alert.get("filter", "r"),
        "magpsf": alert.get("magpsf"),
        "rise_per_day": alert.get("rise_per_day"),
        "fwhm": alert.get("fwhm"),
        "is_real": alert.get("is_real_bogus", 0.5),
        "nearest_kind": nearest["kind"] if nearest else None,
        "nearest_name": nearest.get("name") if nearest else None,
        "nearest_sep_arcsec": nearest["separation_arcsec"] if nearest else None,
        "host_z": nearest.get("z") if nearest else None,
        "ebv": dust.get("ebv"),
        "drb": alert.get("drb"),
        "ndethist": alert.get("ndethist"),
        "elong": alert.get("elong"),
        "tags": alert.get("tags", []),
    }


def build_triage_prompt(features: dict[str, Any]) -> str:
    tag_text = ", ".join(features["tags"]) if features.get("tags") else "(none)"
    nearest = features.get("nearest_name") or features.get("nearest_kind") or "no host"
    return (
        "You are a transient-alert triage agent.\n"
        "Classify this single ZTF-style alert into one of: sn_ia, sn_ii, kn, "
        "tde, asteroid, variable_star, satellite_glint, bad_pixel, artifact, unknown.\n"
        "Respond as JSON matching the provided schema.\n\n"
        "Features:\n"
        f"  ra/dec: ({features['ra']:.4f}, {features['dec']:.4f})\n"
        f"  filter: {features['filter']}\n"
        f"  magpsf: {features['magpsf']}\n"
        f"  rise_per_day: {features['rise_per_day']}\n"
        f"  fwhm: {features['fwhm']}\n"
        f"  real-bogus: {features['is_real']}\n"
        f"  host: {nearest} (sep={features.get('nearest_sep_arcsec')} arcsec, "
        f"z={features.get('host_z')})\n"
        f"  E(B-V): {features['ebv']}\n"
        f"  detections-history: {features['ndethist']}\n"
        f"  elongation: {features['elong']}\n"
        f"  tags: {tag_text}\n"
    )


@register_agent("transient.triage")
async def triage(ctx: TriageContext, alert: dict[str, Any]) -> dict[str, Any]:
    await ctx.emit(Status(phase="crossmatching"))
    await ctx.emit(Progress(current=1, total=4, units="stages", message="crossmatch"))

    xm = await ctx.tool_call(
        "astropy.crossmatch",
        {
            "ra": alert["ra"],
            "dec": alert["dec"],
            "radius_arcsec": 2.0,
            "catalogs": ["PS1", "GAIA_DR3", "GLADE_v23"],
        },
    )
    await ctx.emit(Progress(current=2, total=4, units="stages", message="dust"))
    dust = await ctx.tool_call("dustmaps.query", {"ra": alert["ra"], "dec": alert["dec"]})

    await ctx.emit(Metric(name="crossmatch.hits", value=float(len(xm["matches"])), unit="hits"))
    await ctx.emit(Metric(name="dustmap.queries", value=1.0, unit="queries"))
    await ctx.emit(Status(phase="classifying"))
    await ctx.emit(Progress(current=3, total=4, units="stages", message="classify"))

    features = _features_from(alert, xm, dust)
    prompt = build_triage_prompt(features)
    plan = await ctx.inference(
        prompt=prompt,
        opts={
            "model": "tier-fast/qwen2.5-1.5b",
            "response_format": ALERT_VERDICT_SCHEMA,
            "max_tokens": 256,
        },
    )

    await ctx.emit(Metric(name="cost.inference", value=plan.usage.usd, unit="USD"))

    verdict = dict(plan.parsed or {})
    errs = validate_verdict(verdict)
    if errs:
        # Schema-failed model output: degrade to a safe default rather than
        # blowing up the night.
        verdict = {
            "class": "unknown",
            "score": 0.0,
            "recommended_action": "archive",
            "reasoning": f"verdict failed schema: {errs[0]}",
        }

    await ctx.emit(Thought(text=verdict["reasoning"]))
    cls = verdict["class"]
    await ctx.emit(Metric(name=f"class.{cls}.count", value=1.0, unit="alerts"))

    threshold = float(os.environ.get("ALERT_FOLLOWUP_THRESHOLD", "0.85"))
    if float(verdict["score"]) >= threshold:
        await ctx.emit(Status(phase="followup_delegated"))
        child = await ctx.delegate(
            "transient.followup",
            input={"alert": alert, "verdict": verdict},
            lease={
                "tool.call": ["lightcurve.fetch", "thumbnail.render", "obs_note.write"],
                "model.use": ["tier-fast/*"],
                "cost.budget": [f"USD:{os.environ.get('FOLLOWUP_BUDGET_USD', '0.02')}"],
            },
        )
        verdict["followup_job_id"] = child.job_id

    await ctx.emit(Progress(current=4, total=4, units="stages", message="complete"))
    await ctx.emit(Status(phase="complete"))
    return verdict
