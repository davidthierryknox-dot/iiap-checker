"""The command line (src/iiap/cli.py)."""

from __future__ import annotations

import json
from pathlib import Path

from iiap.cli import main

CASES = Path(__file__).resolve().parent / "cases"


def test_evaluate_prints_the_json_result(capsys):
    assert main(["evaluate", str(CASES / "02_cv_ranking" / "facts.json")]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["tiers"][0]["tier"] == "high_risk"


def test_evaluate_summary_is_readable(capsys):
    assert main(["evaluate", str(CASES / "04_spam_filter" / "facts.json"), "--summary"]) == 0
    out = capsys.readouterr().out
    assert "Headline: Minimal risk (voluntary codes only)" in out
    assert "Failure impact, reported apart from the tier" in out


def test_as_of_option_overrides_the_sheet(capsys):
    assert main(["evaluate", str(CASES / "03_bank_faq_chatbot" / "facts.json"), "--as-of", "2026-07-01"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["as_of"] == "2026-07-01"
    assert result["headline"] == "Transparency risk (Art. 50), applies from 2 Aug 2026"


def test_invalid_fact_sheet_exits_with_2(tmp_path, capsys):
    sheet = tmp_path / "facts.json"
    sheet.write_text(json.dumps({"system": {"name": "x"}, "facts": {"nope": {"evidence": "unread"}}}))
    assert main(["evaluate", str(sheet)]) == 2
    assert "not a fact in the rules file" in capsys.readouterr().err


def test_missing_file_exits_with_2(tmp_path, capsys):
    assert main(["evaluate", str(tmp_path / "missing.json")]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_check_rules_lists_references_to_verify(capsys):
    assert main(["check-rules"]) == 0
    out = capsys.readouterr().out
    assert "valid (rules 0.1.0" in out
    assert "Unverified references, to check against the Official Journal" in out
    assert "- aia Art. 3(1): B0.ai_system, B0.not_ai_system" in out
