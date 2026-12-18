#!/usr/bin/env python3
"""Run the test cases in tests/cases and report what each one returned.

Each case folder holds a fact sheet (facts.json) and the expected answer
(expected.yaml). The expected answer can check:

- status: final or provisional
- headline_contains: phrases the headline must contain
- exactly: collections that must hold exactly these ids
- must_include / must_not_include: ids that must, or must not, be present

Collections: tiers, possible_tiers, outcomes (findings that apply),
human_calls, duties, exits, caveats, flags and failure_impact (those that
apply), evidence_needed.

Usage: python tests/run_cases.py [CASE_DIR ...]
Exit code 0 when every case passes, 1 otherwise.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
try:
    import iiap  # noqa: F401
except ImportError:  # running from a checkout without installing the package
    sys.path.insert(0, str(ROOT / "src"))

import yaml

from iiap.evaluate import evaluate, load_fact_sheet
from iiap.rules import Rules, load_rules

CASES_DIR = Path(__file__).resolve().parent / "cases"
EXPECTED_KEYS = {"case", "brief_expects", "status", "headline_contains", "exactly", "must_include", "must_not_include"}


def applied(notes: list[Mapping[str, Any]]) -> set[str]:
    return {note["id"] for note in notes if note["result"] == "applies"}


COLLECTORS: dict[str, Callable[[Mapping[str, Any]], set[str]]] = {
    "tiers": lambda r: {item["tier"] for item in r["tiers"]},
    "possible_tiers": lambda r: {item["tier"] for item in r["possible_tiers"]},
    "outcomes": lambda r: {item["outcome"] for item in r["findings"] if item["result"] == "applies"},
    "human_calls": lambda r: {item["outcome"] for item in r["human_calls"]},
    "duties": lambda r: {duty["id"] for role in r["duties"].values() for duty in role},
    "exits": lambda r: {item["outcome"] for item in r["exits"]},
    "caveats": lambda r: {item["outcome"] for item in r["caveats"]},
    "flags": lambda r: applied(r["flags"]),
    "failure_impact": lambda r: applied(r["failure_impact"]),
    "evidence_needed": lambda r: {item["fact"] for item in r["evidence_needed"]},
}


@dataclass
class CaseResult:
    name: str
    expected: Mapping[str, Any]
    result: Mapping[str, Any]
    checks: int = 0
    failures: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.failures


def case_dirs() -> list[Path]:
    return sorted(path for path in CASES_DIR.iterdir() if (path / "facts.json").exists())


def check_case(case_dir: Path, rules: Rules) -> CaseResult:
    expected = yaml.safe_load((case_dir / "expected.yaml").read_text(encoding="utf-8"))
    unknown = set(expected) - EXPECTED_KEYS
    if unknown:
        raise ValueError(f"{case_dir.name}/expected.yaml: unknown keys {sorted(unknown)}")
    result = evaluate(rules, load_fact_sheet(case_dir / "facts.json"))
    outcome = CaseResult(case_dir.name, expected, result)

    def check(ok: bool, message: str) -> None:
        outcome.checks += 1
        if not ok:
            outcome.failures.append(message)

    def collect(key: str) -> set[str]:
        if key not in COLLECTORS:
            raise ValueError(f"{case_dir.name}/expected.yaml: unknown collection {key!r}")
        return COLLECTORS[key](result)

    if "status" in expected:
        check(result["status"] == expected["status"],
              f"status: expected {expected['status']}, got {result['status']}")
    for phrase in expected.get("headline_contains", []):
        check(phrase in result["headline"], f"headline: expected it to contain {phrase!r}, got {result['headline']!r}")
    for key, ids in (expected.get("exactly") or {}).items():
        got = collect(key)
        check(got == set(ids), f"{key}: expected exactly {sorted(ids)}, got {sorted(got)}")
    for key, ids in (expected.get("must_include") or {}).items():
        got = collect(key)
        for item in ids:
            check(item in got, f"{key}: expected {item}, got {sorted(got)}")
    for key, ids in (expected.get("must_not_include") or {}).items():
        got = collect(key)
        for item in ids:
            check(item not in got, f"{key}: did not expect {item}")
    return outcome


def describe(case: CaseResult) -> list[str]:
    result = case.result
    duties = {role: [duty["id"].split(".", 1)[1] for duty in items] for role, items in result["duties"].items()}
    lines = [
        f"{'PASS' if case.passed else 'FAIL'}  {case.name}  ({case.checks} checks)",
        f"      Case: {case.expected.get('case', '')}",
        f"      Brief expects: {case.expected.get('brief_expects', '')}",
        f"      Status: {result['status']}",
        f"      Headline: {result['headline']}",
    ]
    if result["human_calls"]:
        lines.append(f"      Human calls: {', '.join(item['outcome'] for item in result['human_calls'])}")
    lines.append(f"      Provider duties: {', '.join(duties['provider']) or 'none'}")
    lines.append(f"      Deployer duties: {', '.join(duties['deployer']) or 'none'}")
    notes = sorted(applied(result["flags"]) | applied(result["failure_impact"]))
    if notes:
        lines.append(f"      Flags and failure impact: {', '.join(notes)}")
    if result["caveats"]:
        lines.append(f"      Caveats: {', '.join(item['outcome'] for item in result['caveats'])}")
    lines += [f"      !! {failure}" for failure in case.failures]
    return lines


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    rules = load_rules()
    dirs = [Path(arg) for arg in args] or case_dirs()
    cases = [check_case(case_dir, rules) for case_dir in dirs]
    print(f"IIAP Checker test cases: rules {rules.meta['rules_version']}, rules sha256 {rules.sha256[:12]}")
    for case in cases:
        print()
        print("\n".join(describe(case)))
    passed = sum(case.passed for case in cases)
    checks = sum(case.checks for case in cases)
    print(f"\n{passed} of {len(cases)} cases pass ({checks} checks).")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
