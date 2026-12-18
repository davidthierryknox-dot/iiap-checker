"""Plain-text summary of a result, for people reading it in a terminal.

The JSON result is the record; this is a readable view of the same content.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .evaluate import format_date


def when(item: Mapping[str, Any]) -> str:
    if not item.get("applies_from"):
        return ""
    verb = "since" if item.get("applies_on_as_of") else "from"
    return f"{verb} {format_date(item['applies_from'])}"


def summary(result: Mapping[str, Any]) -> str:
    provenance = result["provenance"]
    lines = [
        result["system"]["name"],
        f"Assessed as of {format_date(result['as_of'])} with rules {provenance['rules_version']}",
        "",
        f"Headline: {result['headline']}",
        f"Status: {result['status']}",
    ]

    def section(title: str, entries: list[str]) -> None:
        if entries:
            lines.extend(["", title, *entries])

    section("Tiers", [
        f"- {tier['label']}" + (f" ({tier['basis']})" if tier["basis"] else "")
        + (f", applies {when(tier)}" if when(tier) else "") + f". Via {', '.join(tier['from'])}."
        for tier in result["tiers"]
    ])
    section("Possible tiers", [
        f"- {item['label']} via {item['via']}, if {item['if']}" for item in result["possible_tiers"]
    ])
    section("Exits", [
        f"- {exit_['outcome']} ({', '.join(exit_['roles'])}): {exit_['reason']}" for exit_ in result["exits"]
    ])
    calls = []
    for call in result["human_calls"]:
        calls += [
            f"- {call['outcome']} (evidence: {call['evidence']})",
            f"  {call['question']}",
            f"  Yes: {call['if_yes']['summary']}",
            f"  No: {call['if_no']['summary']}",
        ]
        requested = [item["fact"] + ("" if item["evidence"] != "unread" else " (unread)")
                     for item in call["evidence_requested"]]
        if requested:
            calls.append(f"  Evidence to check: {', '.join(requested)}")
    section("Human calls: a person must decide", calls)
    for role in ("provider", "deployer"):
        section(f"{role.capitalize()} duties", [
            f"- {duty['title']}" + (f" ({when(duty)})" if when(duty) else "") + f" [{duty['id']}]"
            for duty in result["duties"][role]
        ])
    section("Evidence needed", [
        f"- {item['fact']}: {item['question']} (needed by {', '.join(item['needed_by'])})"
        for item in result["evidence_needed"]
    ])
    section("Caveats", [f"- {item['outcome']}: {item['text']}" for item in result["caveats"]])
    section("Flags", [
        f"- {note['id']}" + (" (possible)" if note["result"] == "possible" else "") + f": {note['text']}"
        for note in result["flags"]
    ])
    section("Failure impact, reported apart from the tier", [
        f"- {note['id']}" + (" (possible)" if note["result"] == "possible" else "") + f": {note['text']}"
        for note in result["failure_impact"]
    ])
    section("Findings", [
        f"- [{finding['result']}] {finding['outcome']} (evidence: {finding['evidence']}"
        + (", rests on unverified law" if finding["rests_on_unverified"] else "") + f"): {finding['reason']}"
        for finding in result["findings"]
    ])
    return "\n".join(lines) + "\n"
