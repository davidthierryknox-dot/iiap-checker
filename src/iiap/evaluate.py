"""Walk one AI system's fact sheet through the rules file.

The walk visits the branches in meta.walk_order and checks each outcome's
condition in three-valued logic:

- A settled outcome whose condition is true applies: its tier, duties, caveat
  and exit take effect. False means it does not apply. Unknown means a fact it
  needs is unread, so the result is provisional.
- A human-call outcome whose condition is true opens a question for a person.
  The tool never answers it: it records the question, the facts behind it and
  what each answer leads to, then carries on. The result is provisional.
- A settled exit takes the roles it names out of the walk at the end of its
  branch; once no role is left, the walk stops. Every outcome after that is
  recorded as not reached.

Everything the result says is traceable: each finding lists the facts that
decided it with their evidence tags, and the trace lists every outcome.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from . import __version__
from .logic import Verdict, facts_in, merge
from .logic import evaluate as evaluate_condition
from .rules import ROLES, Rules, schema_errors

EVIDENCE_STRENGTH = {"unread": 0, "inferred": 1, "documentary": 2}
PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_]*)\}")
ISO_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class FactSheetError(ValueError):
    """The fact sheet is not valid. ``errors`` lists every problem found."""

    def __init__(self, errors: Iterable[str]):
        self.errors = list(errors)
        lines = "\n".join(f"- {error}" for error in self.errors)
        super().__init__(f"the fact sheet is not valid:\n{lines}")


def load_fact_sheet(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def fact_sheet_errors(rules: Rules, sheet: Any) -> list[str]:
    """Check a fact sheet against its schema and the rules file's fact list."""
    errors = schema_errors("fact_sheet", sheet)
    if errors:
        return errors
    for fact_id, entry in sheet["facts"].items():
        spec = rules.facts.get(fact_id)
        if spec is None:
            errors.append(f"facts.{fact_id}: not a fact in the rules file")
        elif entry["evidence"] != "unread":
            problem = value_problem(spec, entry["value"])
            if problem:
                errors.append(f"facts.{fact_id}: {problem}")
    return errors


def value_problem(spec: Mapping[str, Any], value: Any) -> str | None:
    kind = spec["type"]
    if kind == "bool":
        return None if isinstance(value, bool) else f"expected true or false, got {value!r}"
    if kind == "enum":
        if isinstance(value, str) and value in spec["values"]:
            return None
        return f"expected one of {', '.join(spec['values'])}; got {value!r}"
    if kind == "list":
        if not isinstance(value, list):
            return f"expected a list, got {value!r}"
        unknown = [item for item in value if item not in spec["values"]]
        if unknown:
            return f"unknown values {unknown}; allowed: {', '.join(spec['values'])}"
        if len(set(value)) != len(value):
            return "a value is listed more than once"
        return None
    if kind == "date":
        if isinstance(value, str) and ISO_DATE.match(value):
            try:
                date.fromisoformat(value)
                return None
            except ValueError:
                pass
        return f"expected a date as YYYY-MM-DD, got {value!r}"
    if isinstance(value, str) and value.strip():
        return None
    return f"expected text, got {value!r}"


def evaluate(rules: Rules, sheet: Mapping[str, Any], as_of: date | None = None) -> dict[str, Any]:
    """Evaluate one fact sheet. ``as_of`` overrides the sheet's own date."""
    errors = fact_sheet_errors(rules, sheet)
    if errors:
        raise FactSheetError(errors)
    if as_of is None:
        as_of = date.fromisoformat(sheet["as_of"]) if "as_of" in sheet else date.today()
    walk = Walk(rules, sheet["facts"], as_of)
    walk.run()
    # A JSON round trip hands back plain data that shares nothing with the
    # rules or the sheet, exactly as any other front end would receive it.
    return json.loads(json.dumps(Report(walk, sheet).build(), ensure_ascii=False))


@dataclass
class State:
    """What the walk found for one outcome."""

    outcome: Mapping[str, Any]
    branch: Mapping[str, Any]
    status: str  # true, false, unknown, human_call, skipped, not reached
    verdict: Verdict | None = None
    roles: tuple[str, ...] = ()  # the outcome's roles still in the walk when it was checked


class Walk:
    """Walks the branches in order. Also the context conditions are evaluated in."""

    def __init__(self, rules: Rules, facts: Mapping[str, Any], as_of: date):
        self.rules = rules
        self.facts = facts
        self.as_of = as_of
        self.states: dict[str, State] = {}
        self.active = set(ROLES)
        self._definitions: dict[str, Verdict] = {}

    # -- context for logic.evaluate ------------------------------------------

    def fact(self, fact_id: str) -> tuple[bool, Any]:
        entry = self.facts.get(fact_id)
        if entry is None or entry["evidence"] == "unread":
            return False, None
        return True, entry["value"]

    def definition_verdict(self, name: str) -> Verdict:
        if name not in self._definitions:
            self._definitions[name] = evaluate_condition(self.rules.definitions[name]["when"], self)
        return self._definitions[name]

    def outcome_verdict(self, outcome_id: str) -> Verdict:
        """True if the outcome applies. An open human call counts as unknown."""
        state = self.states.get(outcome_id)
        if state is None or state.verdict is None:  # skipped or not reached
            return Verdict(False, frozenset(), frozenset({outcome_id}))
        depends = state.verdict.outcomes | {outcome_id}
        if state.status == "human_call":
            return Verdict(None, frozenset(), depends)
        return Verdict(state.verdict.value, state.verdict.facts, depends)

    def tier_verdict(self, tier: str) -> Verdict:
        """True if an earlier outcome settled this tier; unknown if one still might."""
        parts = [
            self.outcome_verdict(outcome_id)
            for outcome_id, state in self.states.items()
            if tier in reachable_tiers(state.outcome)
        ]
        for value in (True, None):
            matching = [part for part in parts if part.value is value]
            if matching:
                return merge(value, matching)
        return merge(False, parts)

    # -- the walk ------------------------------------------------------------

    def run(self) -> None:
        stopped = False
        for branch in self.rules.branches:
            exits: set[str] = set()
            for outcome in branch["outcomes"]:
                if stopped:
                    state = State(outcome, branch, "not reached")
                else:
                    state = self.check(outcome, branch)
                    if state.status == "true":
                        exits |= set(outcome.get("exit", ())) & set(state.roles)
                self.states[outcome["id"]] = state
            self.active -= exits
            stopped = stopped or not self.active

    def check(self, outcome: Mapping[str, Any], branch: Mapping[str, Any]) -> State:
        roles = tuple(role for role in outcome.get("roles", ROLES) if role in self.active)
        if not roles:
            return State(outcome, branch, "skipped")
        verdict = evaluate_condition(outcome["when"], self)
        if "human_call" in outcome:
            status = {True: "human_call", False: "false", None: "unknown"}[verdict.value]
        else:
            status = verdict.label
        return State(outcome, branch, status, verdict, roles)


def reachable_tiers(outcome: Mapping[str, Any]) -> set[str]:
    if "human_call" in outcome:
        call = outcome["human_call"]
        return {call[answer]["tier"] for answer in ("if_yes", "if_no") if "tier" in call[answer]}
    return {outcome["tier"]} if "tier" in outcome else set()


def format_date(value: date | str) -> str:
    if isinstance(value, str):
        value = date.fromisoformat(value)
    return f"{value.day} {MONTHS[value.month - 1]} {value.year}"


def plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


class Report:
    """Turns a finished walk into the result document."""

    def __init__(self, walk: Walk, sheet: Mapping[str, Any]):
        self.walk = walk
        self.rules = walk.rules
        self.sheet = sheet
        self.as_of = walk.as_of
        self.fact_order = {fact_id: index for index, fact_id in enumerate(self.rules.facts)}
        self.outcome_order = {outcome_id: index for index, outcome_id in enumerate(self.rules.outcomes)}

    def build(self) -> dict[str, Any]:
        states = self.walk.states
        tiers = self.tiers()
        human_calls = [self.human_call(s) for s in states.values() if s.status == "human_call"]
        evidence_needed = self.evidence_needed()
        possible = self.possible_tiers({tier["tier"] for tier in tiers})
        provisional = any(s.status in ("human_call", "unknown") for s in states.values())
        status = "provisional" if provisional else "final"
        return {
            "system": dict(self.sheet["system"]),
            "as_of": self.as_of.isoformat(),
            "headline": self.headline(tiers, possible, human_calls, evidence_needed, status),
            "status": status,
            "tiers": tiers,
            "possible_tiers": possible,
            "exits": self.exits(),
            "duties": self.duties(),
            "human_calls": human_calls,
            "evidence_needed": evidence_needed,
            "caveats": self.caveats(),
            "flags": [note for note in map(self.note, self.rules.flags) if note],
            "failure_impact": [note for note in map(self.note, self.rules.failure_impact) if note],
            "findings": [self.finding(s) for s in states.values() if s.status in ("true", "human_call", "unknown")],
            "trace": self.trace(),
            "provenance": self.provenance(),
        }

    # -- helpers -------------------------------------------------------------

    def is_unread(self, fact_id: str) -> bool:
        return not self.walk.fact(fact_id)[0]

    def sorted_facts(self, fact_ids: Iterable[str]) -> list[str]:
        return sorted(set(fact_ids), key=lambda fact_id: self.fact_order[fact_id])

    def sorted_outcomes(self, outcome_ids: Iterable[str]) -> list[str]:
        return sorted(set(outcome_ids), key=lambda outcome_id: self.outcome_order[outcome_id])

    def fact_used(self, fact_id: str) -> dict[str, Any]:
        entry = self.walk.facts.get(fact_id)
        if entry is None or entry["evidence"] == "unread":
            return {"fact": fact_id, "value": None, "evidence": "unread"}
        return {"fact": fact_id, "value": entry["value"], "evidence": entry["evidence"]}

    def evidence_tag(self, fact_ids: Iterable[str]) -> str:
        """The weakest tag among the facts; "inferred" if no fact was involved."""
        tags = [self.fact_used(fact_id)["evidence"] for fact_id in fact_ids]
        return min(tags, key=EVIDENCE_STRENGTH.__getitem__) if tags else "inferred"

    def fact_text(self, fact_id: str) -> str:
        known, value = self.walk.fact(fact_id)
        if not known:
            return "unread"
        spec = self.rules.facts[fact_id]
        kind = spec["type"]
        if kind == "bool":
            return "yes" if value else "no"
        if kind == "enum":
            return spec["values"][value]
        if kind == "list":
            return "; ".join(spec["values"][item] for item in value) or "none"
        if kind == "date":
            return format_date(value)
        return str(value)

    def render(self, template: str | None) -> str | None:
        if template is None:
            return None
        return PLACEHOLDER.sub(lambda match: self.fact_text(match.group(1)), template)

    def applies_on_as_of(self, applies_from: str | None) -> bool | None:
        return None if applies_from is None else date.fromisoformat(applies_from) <= self.as_of

    def rests_on_unverified(self, outcome: Mapping[str, Any], depends_on: Iterable[str]) -> bool:
        outcomes = [outcome, *(self.rules.outcomes[other] for other in depends_on)]
        return any(ref["status"] == "unverified" for item in outcomes for ref in item["refs"])

    def open_calls(self, outcome_ids: Iterable[str]) -> list[str]:
        return [o for o in self.sorted_outcomes(outcome_ids) if self.walk.states[o].status == "human_call"]

    def waiting_on(self, verdict: Verdict) -> str:
        """What an unknown verdict waits for: unread facts and open human calls."""
        parts = []
        unread = [fact_id for fact_id in self.sorted_facts(verdict.facts) if self.is_unread(fact_id)]
        if unread:
            parts.append("unread facts: " + ", ".join(unread))
        calls = self.open_calls(verdict.outcomes)
        if calls:
            parts.append("open human calls: " + ", ".join(calls))
        return "; ".join(parts) or "unresolved outcomes"

    def label(self, tier: str) -> str:
        return self.rules.tiers[tier]["label"]

    def rank(self, tier: str) -> int:
        return self.rules.tiers[tier]["rank"]

    # -- sections ------------------------------------------------------------

    def tiers(self) -> list[dict[str, Any]]:
        groups: dict[str, list[State]] = {}
        for state in self.walk.states.values():
            if state.status == "true" and "tier" in state.outcome:
                groups.setdefault(state.outcome["tier"], []).append(state)
        tiers = []
        for tier, group in groups.items():
            dated = [state for state in group if "applies_from" in state.outcome]
            lead = min(dated, key=lambda state: state.outcome["applies_from"]) if dated else group[0]
            applies_from = lead.outcome.get("applies_from")
            tiers.append({
                "tier": tier,
                "label": self.label(tier),
                "basis": self.render(lead.outcome.get("basis")),
                "from": [state.outcome["id"] for state in group],
                "applies_from": applies_from,
                "applies_on_as_of": self.applies_on_as_of(applies_from),
            })
        return sorted(tiers, key=lambda tier: (self.rank(tier["tier"]), self.outcome_order[tier["from"][0]]))

    def possible_tiers(self, settled: set[str]) -> list[dict[str, Any]]:
        possible: list[dict[str, Any]] = []
        for outcome_id, state in self.walk.states.items():
            outcome = state.outcome
            if state.status not in ("human_call", "unknown"):
                continue
            call = outcome.get("human_call")
            if call:
                question = self.render(call["question"])
                before = "" if state.status == "human_call" else (
                    f"the open points go its way ({self.waiting_on(state.verdict)}) and "
                )
                for answer, word in (("if_yes", "yes"), ("if_no", "no")):
                    tier = call[answer].get("tier")
                    if tier and tier not in settled:
                        possible.append({
                            "tier": tier,
                            "label": self.label(tier),
                            "via": outcome_id,
                            "if": f"{before}a person answers {word} to: {question}",
                        })
            elif "tier" in outcome and outcome["tier"] not in settled:
                possible.append({
                    "tier": outcome["tier"],
                    "label": self.label(outcome["tier"]),
                    "via": outcome_id,
                    "if": f"the open points go its way ({self.waiting_on(state.verdict)})",
                })
        return sorted(possible, key=lambda item: (self.rank(item["tier"]), self.outcome_order[item["via"]]))

    def headline(self, tiers: list[dict[str, Any]], possible: list[dict[str, Any]],
                 human_calls: list[dict[str, Any]], evidence_needed: list[dict[str, Any]], status: str) -> str:
        """The settled tier and its date, never a score; what is still open comes last."""
        def phrase(tier: Mapping[str, Any]) -> str:
            text = tier["label"]
            if tier["basis"]:
                text += f" ({tier['basis']})"
            if tier["applies_from"]:
                verb = "applies since" if tier["applies_on_as_of"] else "applies from"
                text += f", {verb} {format_date(tier['applies_from'])}"
            return text

        def labels(items: Iterable[Mapping[str, Any]]) -> list[str]:
            seen: list[str] = []
            for item in items:
                if item["label"] not in seen:
                    seen.append(item["label"])
            return seen

        if tiers:
            text = "; also ".join(phrase(tier) for tier in tiers)
        elif possible:
            text = "Not settled: could be " + " or ".join(labels(possible))
        else:
            text = "Not settled" if status == "provisional" else "No tier reached"
        for state in self.walk.states.values():  # a role leaving without a tier, such as personal use
            if state.status == "true" and "exit" in state.outcome and "tier" not in state.outcome:
                text += f"; {self.render(state.outcome['title'])}"
        if status == "provisional":
            bits = []
            if human_calls:
                bits.append(plural(len(human_calls), "human call") + " open")
            if evidence_needed:
                bits.append(plural(len(evidence_needed), "fact") + " unread")
            if tiers:
                worse = labels(item for item in possible if self.rank(item["tier"]) < self.rank(tiers[0]["tier"]))
                if worse:
                    bits.append("could be " + " or ".join(worse))
            text += "; provisional: " + ", ".join(bits or ["open points remain"])
        return text

    def exits(self) -> list[dict[str, Any]]:
        return [
            {
                "outcome": outcome_id,
                "roles": [role for role in state.outcome["exit"] if role in state.roles],
                "reason": self.render(state.outcome["reason"]),
            }
            for outcome_id, state in self.walk.states.items()
            if state.status == "true" and "exit" in state.outcome
        ]

    def duties(self) -> dict[str, list[dict[str, Any]]]:
        found: dict[str, dict[str, Any]] = {}
        for outcome_id, state in self.walk.states.items():
            if state.status != "true":
                continue
            for duty_id in state.outcome.get("duties", ()):
                spec = self.rules.duties[duty_id]
                if spec["role"] not in state.roles:
                    continue
                applies_from = spec.get("applies_from") or state.outcome.get("applies_from")
                entry = found.setdefault(duty_id, {"from": [], "dates": []})
                entry["from"].append(outcome_id)
                if applies_from:
                    entry["dates"].append(applies_from)
        duties: dict[str, list[dict[str, Any]]] = {role: [] for role in ROLES}
        for duty_id, spec in self.rules.duties.items():  # rules order, for a stable result
            if duty_id not in found:
                continue
            applies_from = min(found[duty_id]["dates"], default=None)
            duties[spec["role"]].append({
                "id": duty_id,
                "title": spec["title"],
                "from": found[duty_id]["from"],
                "applies_from": applies_from,
                "applies_on_as_of": self.applies_on_as_of(applies_from),
                "refs": list(spec["refs"]),
            })
        return duties

    def answer(self, state: State, effect: Mapping[str, Any]) -> dict[str, Any]:
        tier = effect.get("tier")
        return {
            "summary": self.render(effect["summary"]),
            "tier": tier,
            "applies_from": (effect.get("applies_from") or state.outcome.get("applies_from")) if tier else None,
            "duties": [d for d in effect.get("duties", ()) if self.rules.duties[d]["role"] in state.roles],
        }

    def human_call(self, state: State) -> dict[str, Any]:
        outcome = state.outcome
        call = outcome["human_call"]
        facts = self.sorted_facts(state.verdict.facts)
        depends_on = self.sorted_outcomes(state.verdict.outcomes)
        return {
            "outcome": outcome["id"],
            "branch": state.branch["id"],
            "question": self.render(call["question"]),
            "reason": self.render(outcome["reason"]),
            "evidence": self.evidence_tag(facts),
            "facts": [self.fact_used(fact_id) for fact_id in facts],
            "evidence_requested": [self.fact_used(f) for f in outcome.get("evidence_requested", ())],
            "if_yes": self.answer(state, call["if_yes"]),
            "if_no": self.answer(state, call["if_no"]),
            "refs": list(outcome["refs"]),
            "rests_on_unverified": self.rests_on_unverified(outcome, depends_on),
        }

    def evidence_needed(self) -> list[dict[str, Any]]:
        needed: dict[str, list[str]] = {}
        for outcome_id, state in self.walk.states.items():
            if state.status == "unknown":
                wanted = state.verdict.facts
            elif state.status == "human_call":
                wanted = state.outcome.get("evidence_requested", ())
            else:
                continue
            for fact_id in wanted:
                if self.is_unread(fact_id) and outcome_id not in needed.setdefault(fact_id, []):
                    needed[fact_id].append(outcome_id)
        return [
            {"fact": fact_id, "question": self.rules.facts[fact_id]["question"], "needed_by": needed[fact_id]}
            for fact_id in self.sorted_facts(needed)
        ]

    def caveats(self) -> list[dict[str, Any]]:
        return [
            {"outcome": outcome_id, "text": self.render(state.outcome["caveat"]), "refs": list(state.outcome["refs"])}
            for outcome_id, state in self.walk.states.items()
            if state.status == "true" and "caveat" in state.outcome
        ]

    def note(self, note: Mapping[str, Any]) -> dict[str, Any] | None:
        """A flag or failure-impact note: it applies, it might, or it is left out."""
        verdict = evaluate_condition(note["when"], self.walk)
        if verdict.value is False:
            return None
        missing = [] if verdict.value else [f for f in self.sorted_facts(verdict.facts) if self.is_unread(f)]
        return {
            "id": note["id"],
            "result": "applies" if verdict.value else "possible",
            "text": self.render(note["text"]),
            "missing": missing,
            "refs": list(note["refs"]),
        }

    def finding(self, state: State) -> dict[str, Any]:
        outcome = state.outcome
        verdict = state.verdict
        reason = self.render(outcome["reason"])
        if state.status == "unknown":
            result = "undetermined"
            reason = f"Not settled: it depends on {self.waiting_on(verdict)}. If it applies: {reason}"
        else:
            result = "applies" if state.status == "true" else "human_call"
        facts = self.sorted_facts(verdict.facts)
        depends_on = self.sorted_outcomes(verdict.outcomes)
        applies_from = outcome.get("applies_from")
        return {
            "outcome": outcome["id"],
            "branch": state.branch["id"],
            "title": self.render(outcome["title"]),
            "result": result,
            "reason": reason,
            "tier": None if "human_call" in outcome else outcome.get("tier"),
            "roles": list(state.roles),
            "applies_from": applies_from,
            "applies_on_as_of": self.applies_on_as_of(applies_from),
            "evidence": self.evidence_tag(facts),
            "facts": [self.fact_used(fact_id) for fact_id in facts],
            "depends_on": depends_on,
            "refs": list(outcome["refs"]),
            "rests_on_unverified": self.rests_on_unverified(outcome, depends_on),
        }

    def trace(self) -> list[dict[str, Any]]:
        trace = []
        for branch in self.rules.branches:
            outcomes = []
            for outcome in branch["outcomes"]:
                state = self.walk.states[outcome["id"]]
                checked = state.verdict is not None
                fact_ids = facts_in(outcome["when"], self.rules.definitions) if checked else []
                outcomes.append({
                    "id": outcome["id"],
                    "result": state.status,
                    "facts": {fact_id: self.fact_used(fact_id)["value"] for fact_id in fact_ids},
                    "depends_on": self.sorted_outcomes(state.verdict.outcomes) if checked else [],
                })
            reached = any(item["result"] != "not reached" for item in outcomes)
            trace.append({"branch": branch["id"], "title": branch["title"], "reached": reached, "outcomes": outcomes})
        return trace

    def provenance(self) -> dict[str, Any]:
        canonical = json.dumps(self.sheet, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return {
            "rules_version": self.rules.meta["rules_version"],
            "rules_sha256": self.rules.sha256,
            "law": self.rules.meta["law"],
            "fact_sheet_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            "as_of": self.as_of.isoformat(),
            "evaluator_version": __version__,
        }
