"""Three-valued condition logic for the rules file.

Every condition comes out True, False or None (unknown). The connectives follow
Kleene's strong three-valued logic:

- ``all`` is False if any part is False, True if every part is True, and
  unknown otherwise.
- ``any`` is True if any part is True, False if every part is False, and
  unknown otherwise.
- ``not`` swaps True and False and leaves unknown alone.

So an unread fact only matters when it could change the answer: a False gate
inside an ``all`` settles it whatever the other parts say.

Each verdict also carries the facts that decided it. For a True or False result
those are the facts behind the deciding parts; for an unknown result they are
the facts that still need an answer. Findings take their evidence tag from
these facts, and unread ones become "evidence needed".
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

Truth = bool | None

LEAF_OPERATORS = ("is", "equals", "in", "not_in", "contains_any", "is_empty", "before", "on_or_after")


@dataclass(frozen=True)
class Verdict:
    """The value of a condition and what decided it."""

    value: Truth
    facts: frozenset[str] = frozenset()
    outcomes: frozenset[str] = frozenset()

    @property
    def label(self) -> str:
        return {True: "true", False: "false", None: "unknown"}[self.value]


class Context(Protocol):
    """What a condition can look up while it is evaluated."""

    as_of: date

    def fact(self, fact_id: str) -> tuple[bool, Any]:
        """Return (known, value) for a fact."""

    def definition_verdict(self, name: str) -> Verdict: ...

    def outcome_verdict(self, outcome_id: str) -> Verdict: ...

    def tier_verdict(self, tier_id: str) -> Verdict: ...


def merge(value: Truth, parts: Iterable[Verdict]) -> Verdict:
    facts: set[str] = set()
    outcomes: set[str] = set()
    for part in parts:
        facts |= part.facts
        outcomes |= part.outcomes
    return Verdict(value, frozenset(facts), frozenset(outcomes))


def all_of(parts: list[Verdict]) -> Verdict:
    false = [p for p in parts if p.value is False]
    if false:
        return merge(False, false)
    unknown = [p for p in parts if p.value is None]
    if unknown:
        return merge(None, unknown)
    return merge(True, parts)


def any_of(parts: list[Verdict]) -> Verdict:
    true = [p for p in parts if p.value is True]
    if true:
        return merge(True, true)
    unknown = [p for p in parts if p.value is None]
    if unknown:
        return merge(None, unknown)
    return merge(False, parts)


def not_of(part: Verdict) -> Verdict:
    value = None if part.value is None else not part.value
    return Verdict(value, part.facts, part.outcomes)


def as_date(value: str | date) -> date:
    return value if isinstance(value, date) else date.fromisoformat(value)


def compare_date(value: str | date, test: Mapping[str, str]) -> bool:
    (op, bound), = test.items()
    if op == "before":
        return as_date(value) < as_date(bound)
    if op == "on_or_after":
        return as_date(value) >= as_date(bound)
    raise ValueError(f"unknown date test {op!r}")


def leaf_operator(condition: Mapping[str, Any]) -> str:
    (op,) = [key for key in condition if key != "fact"]
    return op


def apply_operator(op: str, value: Any, expected: Any) -> bool:
    if op == "is" or op == "equals":
        return value == expected
    if op == "in":
        return value in expected
    if op == "not_in":
        return value not in expected
    if op == "contains_any":
        return bool(set(value) & set(expected))
    if op == "is_empty":
        return (len(value) == 0) == expected
    if op in ("before", "on_or_after"):
        return compare_date(value, {op: expected})
    raise ValueError(f"unknown operator {op!r}")


def evaluate(condition: Mapping[str, Any], ctx: Context) -> Verdict:
    """Evaluate one condition from the rules file."""
    if "all" in condition:
        return all_of([evaluate(part, ctx) for part in condition["all"]])
    if "any" in condition:
        return any_of([evaluate(part, ctx) for part in condition["any"]])
    if "not" in condition:
        return not_of(evaluate(condition["not"], ctx))
    if "always" in condition:
        return Verdict(True)
    if "def" in condition:
        return ctx.definition_verdict(condition["def"])
    if "outcome" in condition:
        return ctx.outcome_verdict(condition["outcome"])
    if "tier" in condition:
        return ctx.tier_verdict(condition["tier"])
    if "as_of" in condition:
        return Verdict(compare_date(ctx.as_of, condition["as_of"]))
    if "fact" in condition:
        fact_id = condition["fact"]
        op = leaf_operator(condition)
        known, value = ctx.fact(fact_id)
        if not known:
            return Verdict(None, frozenset({fact_id}))
        return Verdict(apply_operator(op, value, condition[op]), frozenset({fact_id}))
    raise ValueError(f"unknown condition {dict(condition)!r}")


def references(condition: Mapping[str, Any]) -> Iterator[tuple[str, Any]]:
    """Yield (kind, item) for everything a condition refers to.

    Kinds: "fact" (the leaf test itself), "def", "outcome", "tier".
    Definitions are not expanded.
    """
    for key in ("all", "any"):
        if key in condition:
            for part in condition[key]:
                yield from references(part)
            return
    if "not" in condition:
        yield from references(condition["not"])
    elif "def" in condition:
        yield "def", condition["def"]
    elif "outcome" in condition:
        yield "outcome", condition["outcome"]
    elif "tier" in condition:
        yield "tier", condition["tier"]
    elif "fact" in condition:
        yield "fact", condition


def facts_in(condition: Mapping[str, Any], definitions: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """Fact ids a condition reads directly or through definitions, in order."""
    seen: list[str] = []
    for kind, item in references(condition):
        if kind == "fact":
            ids = [item["fact"]]
        elif kind == "def":
            ids = facts_in(definitions[item]["when"], definitions)
        else:
            continue
        seen.extend(i for i in ids if i not in seen)
    return seen
