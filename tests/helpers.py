"""Shared test helpers: a baseline fact sheet and ways to bend the rules file."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml

from iiap.rules import DEFAULT_RULES

# Every fact needed to settle a plain minimal-risk AI system. Facts that no
# outcome needs once these are known (gated ones such as social_scoring) are
# left out on purpose: the result must still be final.
BASE_FACTS: dict[str, Any] = {
    "infers_outputs": True,
    "operates_with_autonomy": True,
    "exclusive_military_defence_use": False,
    "sole_purpose_scientific_research": False,
    "purely_personal_use": False,
    "processes_personal_data": False,
    "evaluates_people": False,
    "performs_profiling": False,
    "may_manipulate_behaviour": False,
    "targets_vulnerable_groups": False,
    "builds_face_database_by_untargeted_scraping": False,
    "uses_biometric_data": False,
    "generates_synthetic_content": False,
    "annex_i_product": "none",
    "annex_iii_points": [],
    "interacts_directly_with_people": False,
    "develops_gpai_model": False,
    "substantially_modifies_gpai_model": False,
    "security_function": False,
    "critical_infrastructure_operator": False,
}

UNREAD = {"evidence": "unread", "note": "Not found in the documents."}


def inferred(value: Any) -> dict[str, Any]:
    return {"value": value, "evidence": "inferred", "reasoning": "Test fixture."}


def documentary(value: Any) -> dict[str, Any]:
    return {
        "value": value,
        "evidence": "documentary",
        "source": {"document": "Test document", "location": "p. 1", "quote": "Test quote."},
    }


def make_sheet(as_of: str | None = "2026-12-15", drop: tuple[str, ...] = (), **facts: Any) -> dict[str, Any]:
    """A fact sheet built on BASE_FACTS. Plain values become inferred facts;
    dicts (such as UNREAD or documentary(...)) are used as they are."""
    merged = {key: inferred(value) for key, value in BASE_FACTS.items() if key not in drop}
    for key, value in facts.items():
        merged[key] = value if isinstance(value, dict) else inferred(value)
    sheet: dict[str, Any] = {"system": {"name": "Test system"}, "facts": merged}
    if as_of:
        sheet["as_of"] = as_of
    return sheet


def rules_data() -> dict[str, Any]:
    """A fresh copy of the real rules file as plain data."""
    return copy.deepcopy(yaml.safe_load(DEFAULT_RULES.read_text(encoding="utf-8")))


def write_rules(tmp_path: Path, data: dict[str, Any]) -> Path:
    path = tmp_path / "rules.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def outcome(data: dict[str, Any], outcome_id: str) -> dict[str, Any]:
    """The outcome with this id, inside the rules data (for editing in place)."""
    for branch in data["branches"]:
        for item in branch["outcomes"]:
            if item["id"] == outcome_id:
                return item
    raise KeyError(outcome_id)
