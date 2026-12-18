"""Three-valued condition logic (src/iiap/logic.py)."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from iiap.logic import Verdict, all_of, any_of, evaluate, facts_in, not_of

T, F, U = True, False, None


def v(value: bool | None, *facts: str) -> Verdict:
    return Verdict(value, frozenset(facts))


@pytest.mark.parametrize(
    "a, b, expected",
    [(T, T, T), (T, F, F), (T, U, U), (F, F, F), (F, U, F), (U, U, U)],
)
def test_all_is_kleene_and(a, b, expected):
    assert all_of([v(a), v(b)]).value is expected
    assert all_of([v(b), v(a)]).value is expected


@pytest.mark.parametrize(
    "a, b, expected",
    [(T, T, T), (T, F, T), (T, U, T), (F, F, F), (F, U, U), (U, U, U)],
)
def test_any_is_kleene_or(a, b, expected):
    assert any_of([v(a), v(b)]).value is expected
    assert any_of([v(b), v(a)]).value is expected


@pytest.mark.parametrize("a, expected", [(T, F), (F, T), (U, U)])
def test_not(a, expected):
    assert not_of(v(a)).value is expected


def test_a_false_part_decides_all_and_names_only_its_facts():
    verdict = all_of([v(T, "a"), v(F, "b"), v(U, "c")])
    assert verdict.value is False
    assert verdict.facts == {"b"}


def test_an_unknown_all_names_the_facts_still_needed():
    verdict = all_of([v(T, "a"), v(U, "c"), v(U, "d")])
    assert verdict.value is None
    assert verdict.facts == {"c", "d"}


def test_a_true_all_rests_on_every_part():
    assert all_of([v(T, "a"), v(T, "b")]).facts == {"a", "b"}


def test_a_true_part_decides_any():
    verdict = any_of([v(F, "a"), v(T, "b"), v(U, "c")])
    assert verdict.value is True
    assert verdict.facts == {"b"}


class Ctx:
    """A minimal evaluation context over plain fact values."""

    def __init__(self, facts: dict[str, Any], as_of: date = date(2026, 12, 15)):
        self.facts = facts
        self.as_of = as_of

    def fact(self, fact_id):
        return fact_id in self.facts, self.facts.get(fact_id)

    def definition_verdict(self, name):
        raise AssertionError("no definitions in these tests")

    def outcome_verdict(self, outcome_id):
        raise AssertionError("no outcomes in these tests")

    def tier_verdict(self, tier):
        raise AssertionError("no tiers in these tests")


@pytest.mark.parametrize(
    "condition, facts, expected",
    [
        ({"fact": "x", "is": True}, {"x": True}, True),
        ({"fact": "x", "is": True}, {"x": False}, False),
        ({"fact": "e", "equals": "a"}, {"e": "a"}, True),
        ({"fact": "e", "in": ["a", "b"]}, {"e": "c"}, False),
        ({"fact": "e", "not_in": ["none"]}, {"e": "preparatory_task"}, True),
        ({"fact": "l", "contains_any": ["2", "4a"]}, {"l": ["1c", "4a"]}, True),
        ({"fact": "l", "contains_any": ["2"]}, {"l": []}, False),
        ({"fact": "l", "is_empty": True}, {"l": []}, True),
        ({"fact": "l", "is_empty": False}, {"l": []}, False),
        ({"fact": "d", "before": "2027-12-02"}, {"d": "2027-12-01"}, True),
        ({"fact": "d", "before": "2027-12-02"}, {"d": "2027-12-02"}, False),
        ({"fact": "d", "on_or_after": "2027-12-02"}, {"d": "2027-12-02"}, True),
        ({"as_of": {"before": "2026-12-02"}}, {}, False),
        ({"as_of": {"on_or_after": "2026-12-02"}}, {}, True),
        ({"always": True}, {}, True),
    ],
)
def test_leaf_tests(condition, facts, expected):
    assert evaluate(condition, Ctx(facts)).value is expected


@pytest.mark.parametrize(
    "condition",
    [
        {"fact": "x", "is": True},
        {"fact": "e", "equals": "a"},
        {"fact": "l", "contains_any": ["2"]},
        {"fact": "d", "before": "2027-12-02"},
    ],
)
def test_an_unread_fact_is_unknown_never_no(condition):
    verdict = evaluate(condition, Ctx({}))
    assert verdict.value is None
    assert verdict.facts == {condition["fact"]}


def test_an_unread_fact_does_not_matter_when_another_part_settles_it():
    condition = {"all": [{"fact": "gate", "is": True}, {"fact": "unread", "is": True}]}
    verdict = evaluate(condition, Ctx({"gate": False}))
    assert verdict.value is False
    assert verdict.facts == {"gate"}


def test_facts_in_follows_definitions():
    definitions = {"d": {"when": {"all": [{"fact": "a", "is": True}, {"fact": "b", "is": True}]}}}
    condition = {"any": [{"def": "d"}, {"fact": "c", "is": True}, {"outcome": "B0.x"}]}
    assert facts_in(condition, definitions) == ["a", "b", "c"]
