"""Load the rules file and check it before anything reads it.

Two layers of checks, and a rules file that fails either is rejected with
every problem listed:

1. Shape: schemas/rules.schema.json (JSON Schema 2020-12). The n8n front end
   can run the same check on the same file.
2. References: every fact, definition, outcome, tier, duty and source that a
   rule names must exist; an outcome may only look back up the walk; each fact
   test must suit the fact's type; and every {placeholder} in a text must name
   a fact.

Before both, the file must hold plain data only: string keys, and no value
that YAML would read as a date. That keeps it convertible to JSON one-to-one.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from functools import cache
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match

from .logic import leaf_operator, references

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RULES = REPO_ROOT / "rules" / "eu_ai_act.yaml"
SCHEMA_DIR = REPO_ROOT / "schemas"
ROLES = ("provider", "deployer")

# Which leaf tests suit which fact type. Text facts are evidence only.
OPERATORS_BY_TYPE: dict[str, tuple[str, ...]] = {
    "bool": ("is",),
    "enum": ("equals", "in", "not_in"),
    "list": ("contains_any", "is_empty"),
    "date": ("before", "on_or_after"),
    "text": (),
}
# Tests whose operand must be among the fact's listed values.
VALUE_OPERATORS = ("equals", "in", "not_in", "contains_any")
PLACEHOLDER = re.compile(r"\{([^{}]*)\}")


class RulesError(ValueError):
    """The rules file is not valid. ``errors`` lists every problem found."""

    def __init__(self, path: Path | str, errors: Iterable[str]):
        self.path = Path(path)
        self.errors = list(errors)
        lines = "\n".join(f"- {error}" for error in self.errors)
        super().__init__(f"{path} is not a valid rules file:\n{lines}")


@dataclass(frozen=True)
class Rules:
    """A checked rules file, with its outcomes indexed in walk order."""

    path: Path
    data: Mapping[str, Any]
    sha256: str
    branches: tuple[Mapping[str, Any], ...]
    outcomes: Mapping[str, Mapping[str, Any]]
    branch_of: Mapping[str, str]

    @classmethod
    def build(cls, path: Path, data: Mapping[str, Any], sha256: str) -> Rules:
        by_id = {branch["id"]: branch for branch in data["branches"]}
        branches = tuple(by_id[branch_id] for branch_id in data["meta"]["walk_order"])
        outcomes: dict[str, Mapping[str, Any]] = {}
        branch_of: dict[str, str] = {}
        for branch in branches:
            for outcome in branch["outcomes"]:
                outcomes[outcome["id"]] = outcome
                branch_of[outcome["id"]] = branch["id"]
        return cls(path, data, sha256, branches, outcomes, branch_of)

    @property
    def meta(self) -> Mapping[str, Any]:
        return self.data["meta"]

    @property
    def facts(self) -> Mapping[str, Mapping[str, Any]]:
        return self.data["facts"]

    @property
    def definitions(self) -> Mapping[str, Mapping[str, Any]]:
        return self.data["definitions"]

    @property
    def duties(self) -> Mapping[str, Mapping[str, Any]]:
        return self.data["duties"]

    @property
    def tiers(self) -> Mapping[str, Mapping[str, Any]]:
        return self.data["tiers"]

    @property
    def sources(self) -> Mapping[str, Mapping[str, Any]]:
        return self.data["sources"]

    @property
    def flags(self) -> list[Mapping[str, Any]]:
        return self.data["flags"]

    @property
    def failure_impact(self) -> list[Mapping[str, Any]]:
        return self.data["failure_impact"]

    def refs(self) -> Iterator[tuple[str, Mapping[str, Any]]]:
        """Yield (where, ref) for every legal reference in the file."""
        for duty_id, duty in self.duties.items():
            for ref in duty["refs"]:
                yield f"duties.{duty_id}", ref
        for outcome_id, outcome in self.outcomes.items():
            for ref in outcome["refs"]:
                yield outcome_id, ref
        for note in [*self.flags, *self.failure_impact]:
            for ref in note["refs"]:
                yield note["id"], ref


@cache
def load_schema(name: str) -> dict[str, Any]:
    return json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))


def schema_errors(name: str, instance: Any) -> list[str]:
    """Check an instance against schemas/<name>.schema.json; one line per problem."""
    validator = Draft202012Validator(
        load_schema(name), format_checker=Draft202012Validator.FORMAT_CHECKER
    )
    messages = []
    for error in sorted(validator.iter_errors(instance), key=lambda e: e.json_path):
        best = best_match([error])
        messages.append(f"{best.json_path}: {best.message}")
    return messages


def load_rules(path: str | Path = DEFAULT_RULES) -> Rules:
    """Read and check a rules file. Raises RulesError listing every problem."""
    path = Path(path)
    raw = path.read_bytes()
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise RulesError(path, [f"not valid YAML: {exc}"]) from exc
    errors = list(plain_data_errors(data))
    if not errors:
        errors = schema_errors("rules", data)
    if not errors:
        errors = reference_errors(data)
    if errors:
        raise RulesError(path, errors)
    return Rules.build(path, data, hashlib.sha256(raw).hexdigest())


def plain_data_errors(node: Any, where: str = "$") -> Iterator[str]:
    """Flag anything that would not survive a round trip through JSON."""
    if isinstance(node, Mapping):
        for key, value in node.items():
            if not isinstance(key, str):
                yield f"{where}: key {key!r} is not a string; quote it"
            yield from plain_data_errors(value, f"{where}.{key}")
    elif isinstance(node, list):
        for index, item in enumerate(node):
            yield from plain_data_errors(item, f"{where}[{index}]")
    elif isinstance(node, (date, datetime)):
        yield f"{where}: {node.isoformat()} was read as a date; quote it so it stays a string"
    elif node is not None and not isinstance(node, (str, bool, int, float)):
        yield f"{where}: unsupported value {node!r}"


def reference_errors(data: Mapping[str, Any]) -> list[str]:
    """Check every cross-reference in a rules file that already fits the schema."""
    errors: list[str] = []
    facts = data["facts"]
    definitions = data["definitions"]
    tiers = data["tiers"]
    duties = data["duties"]
    sources = data["sources"]

    # The walk visits every branch once; outcome ids are unique and carry
    # their branch id.
    branch_ids = [branch["id"] for branch in data["branches"]]
    walk_order = data["meta"]["walk_order"]
    for branch_id in sorted({b for b in branch_ids if branch_ids.count(b) > 1}):
        errors.append(f"branches: {branch_id} appears more than once")
    for branch_id in branch_ids:
        if branch_id not in walk_order:
            errors.append(f"meta.walk_order: branch {branch_id} is missing")
    for branch_id in walk_order:
        if branch_id not in branch_ids:
            errors.append(f"meta.walk_order: {branch_id} is not a branch")
    by_id = {branch["id"]: branch for branch in data["branches"]}
    walked = [
        (by_id[branch_id], outcome)
        for branch_id in walk_order
        if branch_id in by_id
        for outcome in by_id[branch_id]["outcomes"]
    ]
    position: dict[str, int] = {}
    for branch, outcome in walked:
        outcome_id = outcome["id"]
        if not outcome_id.startswith(branch["id"] + "."):
            errors.append(f"{outcome_id}: outcome ids in {branch['id']} must start with '{branch['id']}.'")
        if outcome_id in position:
            errors.append(f"{outcome_id}: outcome id used more than once")
        else:
            position[outcome_id] = len(position)

    # Tiers each outcome can reach, settled or through a human call.
    reaches = {outcome["id"]: tiers_reached(outcome) for _, outcome in walked}

    def check_condition(condition: Mapping[str, Any], where: str, *, before: int | None,
                        in_definition: bool = False) -> None:
        for kind, item in references(condition):
            if kind == "fact":
                errors.extend(fact_test_errors(item, facts, where))
            elif kind == "def":
                if item not in definitions:
                    errors.append(f"{where}: unknown definition {item!r}")
            elif in_definition:
                errors.append(f"{where}: a definition may use facts and other definitions only, not {kind} {item!r}")
            elif kind == "outcome":
                if item not in position:
                    errors.append(f"{where}: unknown outcome {item!r}")
                elif before is not None and position[item] >= before:
                    errors.append(f"{where}: refers to {item}, which does not come earlier in the walk")
            elif kind == "tier":
                if item not in tiers:
                    errors.append(f"{where}: unknown tier {item!r}")
                elif before is not None and not any(
                    item in reaches[other] for other, pos in position.items() if pos < before
                ):
                    errors.append(f"{where}: no earlier outcome can reach tier {item!r}")

    for name, definition in definitions.items():
        check_condition(definition["when"], f"definitions.{name}", before=None, in_definition=True)
        errors.extend(placeholder_errors([(f"definitions.{name}", definition["description"])], facts))
    errors.extend(definition_cycles(definitions))

    for duty_id, duty in duties.items():
        if duty_id.split(".", 1)[0] != duty["role"]:
            errors.append(f"duties.{duty_id}: the id must start with its role, {duty['role']}")
        errors.extend(ref_errors(duty["refs"], f"duties.{duty_id}", sources))
        errors.extend(placeholder_errors([(f"duties.{duty_id}", duty["title"])], facts))

    for _, outcome in walked:
        outcome_id = outcome["id"]
        roles = set(outcome.get("roles", ROLES))
        check_condition(outcome["when"], outcome_id, before=position.get(outcome_id))
        effects = [(outcome_id, outcome)]
        texts = [(outcome_id, outcome.get(key, "")) for key in ("title", "reason", "basis", "caveat")]
        call = outcome.get("human_call")
        if call:
            texts.append((f"{outcome_id}.human_call", call["question"]))
            for answer in ("if_yes", "if_no"):
                where = f"{outcome_id}.human_call.{answer}"
                effects.append((where, call[answer]))
                texts += [(where, call[answer].get(key, "")) for key in ("summary", "caveat")]
        for where, effect in effects:
            errors.extend(effect_errors(effect, where, roles, tiers, duties))
        for fact_id in outcome.get("evidence_requested", ()):
            if fact_id not in facts:
                errors.append(f"{outcome_id}: evidence_requested names unknown fact {fact_id!r}")
        errors.extend(placeholder_errors(texts, facts))
        errors.extend(ref_errors(outcome["refs"], outcome_id, sources))

    note_ids: set[str] = set()
    for section in ("flags", "failure_impact"):
        for note in data[section]:
            if note["id"] in note_ids:
                errors.append(f"{section}: {note['id']} is used more than once")
            note_ids.add(note["id"])
            check_condition(note["when"], note["id"], before=None)
            errors.extend(placeholder_errors([(note["id"], note["text"])], facts))
            errors.extend(ref_errors(note["refs"], note["id"], sources))
    return errors


def tiers_reached(outcome: Mapping[str, Any]) -> set[str]:
    """Tiers an outcome sets when it applies, or that either answer to its human call sets."""
    reached = {outcome["tier"]} if "tier" in outcome else set()
    call = outcome.get("human_call")
    if call:
        reached |= {call[answer]["tier"] for answer in ("if_yes", "if_no") if "tier" in call[answer]}
    return reached


def fact_test_errors(test: Mapping[str, Any], facts: Mapping[str, Any], where: str) -> list[str]:
    fact_id = test["fact"]
    spec = facts.get(fact_id)
    if spec is None:
        return [f"{where}: unknown fact {fact_id!r}"]
    op = leaf_operator(test)
    kind = spec["type"]
    if op not in OPERATORS_BY_TYPE[kind]:
        allowed = ", ".join(OPERATORS_BY_TYPE[kind]) or "none"
        return [f"{where}: test {op!r} does not suit {fact_id}, a {kind} fact (allowed: {allowed})"]
    if op in VALUE_OPERATORS:
        operand = test[op]
        values = [operand] if isinstance(operand, str) else operand
        unknown = [value for value in values if value not in spec["values"]]
        if unknown:
            return [f"{where}: {fact_id} has no value {', '.join(map(repr, unknown))}"]
    return []


def effect_errors(effect: Mapping[str, Any], where: str, roles: set[str],
                  tiers: Mapping[str, Any], duties: Mapping[str, Any]) -> list[str]:
    errors = []
    tier = effect.get("tier")
    exits = set(effect.get("exit", ()))
    if tier is not None and tier not in tiers:
        errors.append(f"{where}: unknown tier {tier!r}")
    elif tier is not None and tiers[tier].get("exit") and exits != set(ROLES):
        errors.append(f"{where}: tier {tier!r} ends the walk, so it must exit both roles")
    if not exits <= roles:
        errors.append(f"{where}: exits {', '.join(sorted(exits - roles))}, a role the outcome does not cover")
    for duty_id in effect.get("duties", ()):
        duty = duties.get(duty_id)
        if duty is None:
            errors.append(f"{where}: unknown duty {duty_id!r}")
        elif duty["role"] not in roles:
            errors.append(f"{where}: duty {duty_id} is for the {duty['role']}, a role the outcome does not cover")
    return errors


def definition_cycles(definitions: Mapping[str, Mapping[str, Any]]) -> list[str]:
    errors: list[str] = []
    state: dict[str, str] = {}

    def visit(name: str, trail: list[str]) -> None:
        if state.get(name) == "done":
            return
        if state.get(name) == "visiting":
            cycle = trail[trail.index(name):] + [name]
            errors.append(f"definitions: cycle {' -> '.join(cycle)}")
            return
        state[name] = "visiting"
        for kind, item in references(definitions[name]["when"]):
            if kind == "def" and item in definitions:
                visit(item, trail + [name])
        state[name] = "done"

    for name in definitions:
        visit(name, [])
    return errors


def placeholder_errors(texts: Iterable[tuple[str, str]], facts: Mapping[str, Any]) -> list[str]:
    errors = []
    for where, text in texts:
        for name in PLACEHOLDER.findall(text or ""):
            if name not in facts:
                errors.append(f"{where}: placeholder {{{name}}} is not a fact")
    return errors


def ref_errors(refs: Iterable[Mapping[str, Any]], where: str, sources: Mapping[str, Any]) -> list[str]:
    return [
        f"{where}: unknown source {ref['source']!r} for {ref['article']}"
        for ref in refs
        if ref["source"] not in sources
    ]


def review_list(rules: Rules) -> dict[str, dict[tuple[str, str], list[str]]]:
    """References a person still has to check, grouped by provision.

    "unverified": not yet checked against the Official Journal.
    "no_page": marked verified but without an OJ page number.
    """
    review: dict[str, dict[tuple[str, str], list[str]]] = {"unverified": {}, "no_page": {}}
    for where, ref in rules.refs():
        if ref["status"] == "unverified":
            group = review["unverified"]
        elif "oj_page" not in ref:
            group = review["no_page"]
        else:
            continue
        places = group.setdefault((ref["source"], ref["article"]), [])
        if where not in places:
            places.append(where)
    return review
