"""The four test cases from the brief, plus their two variants (tests/cases)."""

from __future__ import annotations

import pytest

from iiap.evaluate import evaluate, load_fact_sheet
from iiap.rules import schema_errors
from run_cases import case_dirs, check_case

CASES = case_dirs()


def test_all_six_cases_are_present():
    assert [case.name for case in CASES] == [
        "01_shop_emotion_cameras",
        "02_cv_ranking",
        "03_bank_faq_chatbot",
        "03b_bank_chatbot_loan_eligibility",
        "04_spam_filter",
        "04b_spam_filter_critical_infrastructure",
    ]


@pytest.mark.parametrize("case_dir", CASES, ids=[case.name for case in CASES])
def test_case_gives_the_expected_answer(case_dir, rules):
    outcome = check_case(case_dir, rules)
    assert outcome.checks > 0
    assert outcome.failures == []


@pytest.mark.parametrize("case_dir", CASES, ids=[case.name for case in CASES])
def test_case_result_fits_the_result_schema(case_dir, rules):
    result = evaluate(rules, load_fact_sheet(case_dir / "facts.json"))
    assert schema_errors("result", result) == []
