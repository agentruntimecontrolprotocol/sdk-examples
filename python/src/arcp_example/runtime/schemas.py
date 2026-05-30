"""JSON schemas used by the triage / followup agents."""

from __future__ import annotations

from typing import Any

ALERT_VERDICT_CLASSES = (
    "sn_ia",
    "sn_ii",
    "kn",
    "tde",
    "asteroid",
    "variable_star",
    "satellite_glint",
    "bad_pixel",
    "artifact",
    "unknown",
)

ALERT_VERDICT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["class", "score", "recommended_action", "reasoning"],
    "properties": {
        "class": {"type": "string", "enum": list(ALERT_VERDICT_CLASSES)},
        "score": {"type": "number", "minimum": 0.0, "maximum": 1.0},
        "recommended_action": {
            "type": "string",
            "enum": ["followup", "archive", "ignore"],
        },
        "reasoning": {"type": "string", "minLength": 1, "maxLength": 2000},
        "followup_job_id": {"type": ["string", "null"]},
    },
}


def validate_verdict(verdict: dict[str, Any]) -> list[str]:
    """Tiny JSON-Schema-ish validator. Returns a list of error strings (empty = OK).

    The example test suite uses this rather than pulling in ``jsonschema``
    for ~50KB of dependency just to lint five fields.
    """
    errors: list[str] = []
    if not isinstance(verdict, dict):
        return ["verdict must be an object"]
    required = ALERT_VERDICT_SCHEMA["required"]
    for key in required:
        if key not in verdict:
            errors.append(f"missing required field: {key}")
    cls = verdict.get("class")
    if cls is not None and cls not in ALERT_VERDICT_CLASSES:
        errors.append(f"class {cls!r} not in enum")
    score = verdict.get("score")
    if score is not None and not (isinstance(score, (int, float)) and 0.0 <= score <= 1.0):
        errors.append("score must be a number in [0, 1]")
    action = verdict.get("recommended_action")
    if action is not None and action not in ("followup", "archive", "ignore"):
        errors.append(f"recommended_action {action!r} not in enum")
    reasoning = verdict.get("reasoning")
    if reasoning is not None and (not isinstance(reasoning, str) or not reasoning):
        errors.append("reasoning must be a non-empty string")
    return errors
