"""The evaluator (src/iiap/evaluate.py), on small fact sheets built from a baseline."""

from __future__ import annotations

from datetime import date

import pytest

from helpers import UNREAD, documentary, make_sheet
from iiap.evaluate import FactSheetError, evaluate
from iiap.rules import schema_errors


def ids(items, key="outcome"):
    return [item[key] for item in items]


def duty_ids(result, role):
    return [duty["id"] for duty in result["duties"][role]]


def trace_result(result, outcome_id):
    for branch in result["trace"]:
        for item in branch["outcomes"]:
            if item["id"] == outcome_id:
                return item["result"]
    raise KeyError(outcome_id)


def test_baseline_is_minimal_and_final(rules):
    result = evaluate(rules, make_sheet())
    assert result["status"] == "final"
    assert result["headline"] == "Minimal risk (voluntary codes only)"
    assert ids(result["tiers"], "tier") == ["minimal"]
    assert duty_ids(result, "provider") == ["provider.ai_literacy"]
    assert duty_ids(result, "deployer") == ["deployer.ai_literacy"]
    assert schema_errors("result", result) == []


def test_unread_fact_that_cannot_change_the_answer_keeps_it_final(rules):
    # social_scoring only matters when the system evaluates people, and it does not.
    result = evaluate(rules, make_sheet(social_scoring=UNREAD))
    assert result["status"] == "final"
    assert result["evidence_needed"] == []


def test_missing_fact_makes_the_result_provisional_and_is_asked_for(rules):
    result = evaluate(rules, make_sheet(drop=("builds_face_database_by_untargeted_scraping",)))
    assert result["status"] == "provisional"
    assert result["tiers"] == []
    assert result["headline"] == "Not settled: could be Prohibited or Minimal risk; provisional: 1 fact unread"
    (needed,) = result["evidence_needed"]
    assert needed["fact"] == "builds_face_database_by_untargeted_scraping"
    assert needed["needed_by"] == ["B3.face_scraping", "B8.minimal"]
    finding = next(f for f in result["findings"] if f["outcome"] == "B3.face_scraping")
    assert finding["result"] == "undetermined"
    assert finding["evidence"] == "unread"


def test_unread_and_missing_facts_are_treated_alike(rules):
    dropped = evaluate(rules, make_sheet(drop=("uses_biometric_data",)))
    unread = evaluate(rules, make_sheet(uses_biometric_data=UNREAD))
    for key in ("status", "headline", "tiers", "possible_tiers", "evidence_needed", "findings"):
        assert dropped[key] == unread[key], key


def test_not_an_ai_system_exits_and_records_why(rules):
    result = evaluate(rules, make_sheet(infers_outputs=False))
    assert result["status"] == "final"
    assert result["headline"] == "Not an AI system (Art. 3(1))"
    assert result["exits"] == [{
        "outcome": "B0.not_ai_system",
        "roles": ["provider", "deployer"],
        "reason": rules.outcomes["B0.not_ai_system"]["reason"],
    }]
    assert ids(result["flags"], "id") == ["flag.gdpr_may_apply"]
    assert result["duties"] == {"provider": [], "deployer": []}
    assert [branch["reached"] for branch in result["trace"]] == [True] + [False] * 8
    assert trace_result(result, "B8.minimal") == "not reached"


def test_purely_personal_use_takes_out_the_deployer_only(rules):
    result = evaluate(rules, make_sheet(purely_personal_use=True, interacts_directly_with_people=True))
    assert result["headline"] == (
        "Transparency risk (Art. 50), applies since 2 Aug 2026; Deployer excluded: purely personal use"
    )
    assert result["exits"][0]["outcome"] == "B1.personal_use"
    assert result["exits"][0]["roles"] == ["deployer"]
    assert duty_ids(result, "deployer") == []
    assert duty_ids(result, "provider") == ["provider.art50_1", "provider.ai_literacy"]
    assert "flag.gdpr_may_apply" in ids(result["flags"], "id")
    assert trace_result(result, "B6.inform_exposed_people") == "skipped"


def test_a_settled_ban_stops_the_walk_after_its_branch(rules):
    result = evaluate(rules, make_sheet(evaluates_people=True, predicts_crime_from_profiling_only=True,
                                        social_scoring=False))
    assert result["status"] == "final"
    assert result["headline"] == "Prohibited (Art. 5(1)(d)), applies since 2 Feb 2025"
    assert duty_ids(result, "provider") == ["provider.art5_ban"]
    assert duty_ids(result, "deployer") == ["deployer.art5_ban"]
    reached = {branch["branch"]: branch["reached"] for branch in result["trace"]}
    assert reached == {"B0": True, "B1": True, "B3": True, "B4": False, "B5": False,
                       "B2": False, "B6": False, "B7": False, "B8": False}


def test_a_human_call_is_left_open_and_the_walk_carries_on(rules):
    result = evaluate(rules, make_sheet(may_manipulate_behaviour=documentary(True)))
    assert result["status"] == "provisional"
    (call,) = result["human_calls"]
    assert call["outcome"] == "B3.manipulation"
    assert call["evidence"] == "documentary"
    assert call["if_yes"]["tier"] == "prohibited"
    assert call["if_no"]["tier"] is None
    assert call["rests_on_unverified"] is True
    assert ids(result["possible_tiers"], "tier") == ["prohibited", "minimal"]
    assert result["headline"] == "Not settled: could be Prohibited or Minimal risk; provisional: 1 human call open"
    assert trace_result(result, "B8.ai_literacy") == "true"


def test_claimed_art6_3_exemption_without_profiling_asks_for_the_assessment(rules):
    result = evaluate(rules, make_sheet(annex_iii_points=["4a"], art6_3_condition="preparatory_task",
                                        art6_3_assessment=UNREAD, placed_on_market_on="2028-03-01",
                                        deployer_puts_own_name_or_trademark=False,
                                        deployer_substantially_modifies=False,
                                        deployer_changes_intended_purpose=False))
    (call,) = result["human_calls"]
    assert call["outcome"] == "B5.exemption_claimed"
    assert call["evidence_requested"] == [{"fact": "art6_3_assessment", "value": None, "evidence": "unread"}]
    assert call["if_yes"]["duties"] == ["provider.art6_3_documentation"]
    assert call["if_no"]["tier"] == "high_risk"
    assert ids(result["evidence_needed"], "fact") == ["art6_3_assessment"]
    assert "preparatory task" in call["reason"]


def test_profiling_keeps_an_annex_iii_use_high_risk_whatever_exemption_is_claimed(rules):
    result = evaluate(rules, make_sheet(annex_iii_points=["4a"], performs_profiling=True, evaluates_people=True,
                                        social_scoring=False, predicts_crime_from_profiling_only=False,
                                        art6_3_condition="preparatory_task", placed_on_market_on="2028-03-01",
                                        deployer_puts_own_name_or_trademark=False,
                                        deployer_substantially_modifies=False,
                                        deployer_changes_intended_purpose=False))
    assert result["status"] == "final"
    assert ids(result["tiers"], "tier") == ["high_risk"]
    assert result["human_calls"] == []
    assert result["caveats"] == []  # placed on the market after 2 Dec 2027


def test_buyer_branding_a_high_risk_system_becomes_its_provider(rules):
    result = evaluate(rules, make_sheet(annex_iii_points=["5b"], art6_3_condition="none",
                                        placed_on_market_on="2028-03-01",
                                        deployer_puts_own_name_or_trademark=True))
    assert "deployer.becomes_provider" in duty_ids(result, "deployer")
    assert "provider.art25_cooperation" in duty_ids(result, "provider")


def test_buyer_facts_are_needed_only_once_the_system_is_high_risk(rules):
    result = evaluate(rules, make_sheet(annex_iii_points=["5b"], art6_3_condition="none",
                                        placed_on_market_on="2028-03-01"))
    assert result["status"] == "provisional"
    assert ids(result["evidence_needed"], "fact") == [
        "deployer_puts_own_name_or_trademark", "deployer_substantially_modifies", "deployer_changes_intended_purpose",
    ]
    assert all(item["needed_by"] == ["B2.deployer_becomes_provider"] for item in result["evidence_needed"])


def test_annex_i_safety_component_is_high_risk_from_august_2028(rules):
    result = evaluate(rules, make_sheet(annex_i_product="section_a", third_party_assessment_for_health_safety=True,
                                        ai_is_the_product=False, provider_states_safety_purpose=True,
                                        deployer_puts_own_name_or_trademark=False,
                                        deployer_substantially_modifies=False,
                                        deployer_changes_intended_purpose=False))
    assert result["headline"] == "High risk (Annex I product, Art. 6(1)), applies from 2 Aug 2028"


def test_annex_i_component_with_a_non_safety_purpose_is_a_human_call(rules):
    result = evaluate(rules, make_sheet(annex_i_product="section_a", third_party_assessment_for_health_safety=True,
                                        ai_is_the_product=False, provider_states_safety_purpose=False,
                                        deployer_puts_own_name_or_trademark=False,
                                        deployer_substantially_modifies=False,
                                        deployer_changes_intended_purpose=False))
    assert ids(result["human_calls"]) == ["B4.failure_call"]


def test_third_party_check_only_for_other_risks_is_not_the_annex_i_route(rules):
    result = evaluate(rules, make_sheet(annex_i_product="section_a", third_party_assessment_for_health_safety=False))
    assert result["status"] == "final"
    assert ids(result["tiers"], "tier") == ["minimal"]


def test_the_assessment_date_moves_dates_and_transitions(rules):
    generative = dict(generates_synthetic_content=True, can_generate_intimate_imagery_or_csam=False,
                      deployer_uses_for_intimate_or_csam=False, produces_deepfakes=False,
                      publishes_ai_text_on_public_interest=False, placed_on_market_on="2026-03-01")
    before = evaluate(rules, make_sheet(**generative), as_of=date(2026, 11, 20))
    after = evaluate(rules, make_sheet(**generative))
    assert ids(before["caveats"]) == ["B6.marking_transition"]
    assert after["caveats"] == []
    assert before["headline"] == "Transparency risk (Art. 50), applies since 2 Aug 2026"
    early = evaluate(rules, make_sheet(**generative), as_of=date(2026, 7, 1))
    assert early["headline"] == "Transparency risk (Art. 50), applies from 2 Aug 2026"
    assert early["tiers"][0]["applies_on_as_of"] is False
    assert early["provenance"]["as_of"] == "2026-07-01"


def test_new_intimate_imagery_ban_needs_a_human_call_on_safeguards(rules):
    result = evaluate(rules, make_sheet(generates_synthetic_content=True, can_generate_intimate_imagery_or_csam=True,
                                        intimate_or_csam_intended_purpose=False, intimate_or_csam_foreseeable=True,
                                        abuse_safeguards=["refusal_training", "output_filters"],
                                        deployer_uses_for_intimate_or_csam=False, produces_deepfakes=False,
                                        publishes_ai_text_on_public_interest=False))
    (call,) = result["human_calls"]
    assert call["outcome"] == "B3.intimate_or_csam_safeguards"
    assert "(refusal training; output filters)" in call["question"]
    assert call["if_no"]["duties"] == ["provider.art5_ban"]
    assert call["rests_on_unverified"] is False


def test_evidence_tag_is_the_weakest_of_the_facts_used(rules):
    result = evaluate(rules, make_sheet(infers_outputs=documentary(True), operates_with_autonomy=documentary(True)))
    finding = next(f for f in result["findings"] if f["outcome"] == "B0.ai_system")
    assert finding["evidence"] == "documentary"
    result = evaluate(rules, make_sheet(infers_outputs=documentary(True)))
    finding = next(f for f in result["findings"] if f["outcome"] == "B0.ai_system")
    assert finding["evidence"] == "inferred"


def test_result_is_deterministic_and_records_provenance(rules):
    first = evaluate(rules, make_sheet())
    second = evaluate(rules, make_sheet())
    assert first == second
    assert first["provenance"]["rules_sha256"] == rules.sha256
    assert first["provenance"]["rules_version"] == "0.1.0"
    changed = evaluate(rules, make_sheet(security_function=True))
    assert changed["provenance"]["fact_sheet_sha256"] != first["provenance"]["fact_sheet_sha256"]


@pytest.mark.parametrize(
    "facts, message",
    [
        ({"no_such_fact": {"value": True, "evidence": "inferred", "reasoning": "x"}}, "not a fact in the rules file"),
        ({"infers_outputs": {"value": "yes", "evidence": "inferred", "reasoning": "x"}}, "expected true or false"),
        ({"annex_i_product": {"value": "section_c", "evidence": "inferred", "reasoning": "x"}}, "expected one of"),
        ({"annex_iii_points": {"value": ["9z"], "evidence": "inferred", "reasoning": "x"}}, "unknown values"),
        ({"placed_on_market_on": {"value": "1 April 2025", "evidence": "inferred", "reasoning": "x"}},
         "expected a date"),
        ({"infers_outputs": {"value": True, "evidence": "documentary"}}, "is not valid under any of the given schemas"),
        ({"infers_outputs": {"value": True, "evidence": "unread"}}, "is not valid under any of the given schemas"),
    ],
)
def test_invalid_fact_sheets_are_rejected(rules, facts, message):
    sheet = make_sheet()
    sheet["facts"].update(facts)
    with pytest.raises(FactSheetError) as caught:
        evaluate(rules, sheet)
    assert message in "\n".join(caught.value.errors)


def test_sheet_without_a_date_uses_the_given_date(rules):
    result = evaluate(rules, make_sheet(as_of=None), as_of=date(2027, 1, 4))
    assert result["as_of"] == "2027-01-04"
