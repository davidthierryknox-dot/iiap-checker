"""Command line: ``iiap evaluate`` and ``iiap check-rules``.

Exit codes: 0 on success, 2 when the rules file or the fact sheet is not valid.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .evaluate import FactSheetError, evaluate, load_fact_sheet
from .report import summary
from .rules import DEFAULT_RULES, RulesError, load_rules, review_list


def iso_date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"not a date as YYYY-MM-DD: {text!r}") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="iiap", description="EU AI Act rating tool.")
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("evaluate", help="rate one AI system from its fact sheet")
    run.add_argument("facts", type=Path, help="fact sheet (JSON)")
    run.add_argument("--as-of", type=iso_date, help="assessment date, YYYY-MM-DD (default: the sheet's as_of, else today)")
    run.add_argument("--rules", type=Path, default=DEFAULT_RULES, help="rules file (default: rules/eu_ai_act.yaml)")
    run.add_argument("--summary", action="store_true", help="print a readable summary instead of the JSON result")

    check = commands.add_parser("check-rules", help="check the rules file and list references still to verify")
    check.add_argument("--rules", type=Path, default=DEFAULT_RULES, help="rules file (default: rules/eu_ai_act.yaml)")
    return parser


def run_evaluate(args: argparse.Namespace) -> int:
    rules = load_rules(args.rules)
    try:
        sheet = load_fact_sheet(args.facts)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read {args.facts}: {exc}", file=sys.stderr)
        return 2
    result = evaluate(rules, sheet, as_of=args.as_of)
    if args.summary:
        sys.stdout.write(summary(result))
    else:
        json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
    return 0


def run_check_rules(args: argparse.Namespace) -> int:
    rules = load_rules(args.rules)
    meta = rules.meta
    print(f"{rules.path}: valid (rules {meta['rules_version']}, last checked {meta['last_checked']})")
    print(f"sha256 {rules.sha256}")
    print(
        f"{len(rules.branches)} branches, {len(rules.outcomes)} outcomes, {len(rules.facts)} facts, "
        f"{len(rules.definitions)} definitions, {len(rules.duties)} duties, "
        f"{len(rules.flags)} flags, {len(rules.failure_impact)} failure-impact notes"
    )
    review = review_list(rules)
    headings = {
        "unverified": "Unverified references, to check against the Official Journal",
        "no_page": "Verified references without an OJ page",
    }
    for key, heading in headings.items():
        groups = review[key]
        print(f"\n{heading} ({len(groups)} provisions):")
        for (source, article), places in groups.items():
            print(f"- {source} {article}: {', '.join(places)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handlers = {"evaluate": run_evaluate, "check-rules": run_check_rules}
    try:
        return handlers[args.command](args)
    except (RulesError, FactSheetError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
