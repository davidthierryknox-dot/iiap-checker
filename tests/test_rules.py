"""The rules file and its loader (src/iiap/rules.py)."""

from __future__ import annotations

import json

import pytest
import yaml

from helpers import outcome, rules_data, write_rules
from iiap.rules import DEFAULT_RULES, RulesError, load_rules, review_list


def rejected(tmp_path, data) -> str:
    with pytest.raises(RulesError) as caught:
        load_rules(write_rules(tmp_path, data))
    return "\n".join(caught.value.errors)


def test_the_rules_file_loads(rules):
    assert [branch["id"] for branch in rules.branches] == ["B0", "B1", "B3", "B4", "B5", "B2", "B6", "B7", "B8"]
    assert len(rules.sha256) == 64


def test_the_rules_file_converts_to_json_unchanged():
    data = rules_data()
    assert json.loads(json.dumps(data)) == data


def test_every_legal_reference_has_a_status(rules):
    assert {ref["status"] for _, ref in rules.refs()} == {"verified", "unverified"}


def test_branches_the_brief_does_not_mark_verified_stay_unverified(rules):
    for outcome_id in ["B0.ai_system", "B1.military_defence", "B3.manipulation", "B3.crime_prediction",
                       "B2.deployer_becomes_provider", "B7.gpai_model_provider"]:
        assert all(ref["status"] == "unverified" for ref in rules.outcomes[outcome_id]["refs"]), outcome_id


def test_every_verified_reference_carries_its_oj_page(rules):
    for where, ref in rules.refs():
        if ref["status"] == "verified":
            assert ref.get("oj_page"), where


def test_review_list_groups_unverified_references(rules):
    review = review_list(rules)
    assert ("aia", "Art. 3(1)") in review["unverified"]
    assert review["unverified"][("aia", "Art. 3(1)")] == ["B0.ai_system", "B0.not_ai_system"]


def test_review_list_names_a_verified_reference_without_a_page(tmp_path):
    data = rules_data()
    del outcome(data, "B8.minimal")["refs"][0]["oj_page"]
    review = review_list(load_rules(write_rules(tmp_path, data)))
    assert review["no_page"] == {("aia", "Art. 95"): ["B8.minimal"]}


def test_unknown_fact_is_rejected(tmp_path):
    data = rules_data()
    outcome(data, "B0.ai_system")["when"]["all"][0]["fact"] = "no_such_fact"
    assert "B0.ai_system: unknown fact 'no_such_fact'" in rejected(tmp_path, data)


def test_reference_to_a_later_outcome_is_rejected(tmp_path):
    data = rules_data()
    outcome(data, "B3.face_scraping")["when"] = {"outcome": "B8.minimal"}
    assert "refers to B8.minimal, which does not come earlier in the walk" in rejected(tmp_path, data)


def test_test_that_does_not_suit_the_fact_type_is_rejected(tmp_path):
    data = rules_data()
    data["definitions"]["annex_i_route"]["when"]["all"][0] = {"fact": "annex_i_product", "is": True}
    assert "test 'is' does not suit annex_i_product, a enum fact" in rejected(tmp_path, data)


def test_enum_value_that_does_not_exist_is_rejected(tmp_path):
    data = rules_data()
    data["definitions"]["annex_i_route"]["when"]["all"][0] = {"fact": "annex_i_product", "equals": "section_c"}
    assert "annex_i_product has no value 'section_c'" in rejected(tmp_path, data)


def test_unquoted_date_is_rejected(tmp_path):
    text = DEFAULT_RULES.read_text(encoding="utf-8").replace(
        'applies_from: "2025-02-02"', "applies_from: 2025-02-02", 1
    )
    path = tmp_path / "rules.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(RulesError, match="was read as a date; quote it"):
        load_rules(path)


def test_tier_test_before_any_outcome_can_reach_the_tier_is_rejected(tmp_path):
    data = rules_data()
    data["meta"]["walk_order"] = ["B0", "B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8"]
    assert "B2.deployer_becomes_provider: no earlier outcome can reach tier 'high_risk'" in rejected(tmp_path, data)


def test_branch_missing_from_walk_order_is_rejected(tmp_path):
    data = rules_data()
    data["meta"]["walk_order"].remove("B7")
    errors = rejected(tmp_path, data)
    assert "meta.walk_order: branch B7 is missing" in errors


def test_duplicate_outcome_id_is_rejected(tmp_path):
    data = rules_data()
    outcome(data, "B0.not_ai_system")["id"] = "B0.ai_system"
    assert "B0.ai_system: outcome id used more than once" in rejected(tmp_path, data)


def test_placeholder_that_is_not_a_fact_is_rejected(tmp_path):
    data = rules_data()
    outcome(data, "B0.ai_system")["reason"] = "It uses {no_such_fact}."
    assert "placeholder {no_such_fact} is not a fact" in rejected(tmp_path, data)


def test_definition_cycle_is_rejected(tmp_path):
    data = rules_data()
    data["definitions"]["loop_a"] = {"description": "a", "when": {"def": "loop_b"}}
    data["definitions"]["loop_b"] = {"description": "b", "when": {"def": "loop_a"}}
    assert "definitions: cycle loop_a -> loop_b -> loop_a" in rejected(tmp_path, data)


def test_definition_may_not_use_outcomes(tmp_path):
    data = rules_data()
    data["definitions"]["generative"]["when"] = {"outcome": "B0.ai_system"}
    assert "a definition may use facts and other definitions only" in rejected(tmp_path, data)


def test_duty_for_a_role_the_outcome_does_not_cover_is_rejected(tmp_path):
    data = rules_data()
    outcome(data, "B6.disclose_ai_interaction")["duties"] = ["deployer.art50_3"]
    assert "duty deployer.art50_3 is for the deployer, a role the outcome does not cover" in rejected(tmp_path, data)


def test_schema_problems_are_reported_with_their_path(tmp_path):
    data = rules_data()
    del outcome(data, "B0.ai_system")["reason"]
    assert "'reason' is a required property" in rejected(tmp_path, data)


def test_human_call_outcome_may_not_settle_a_tier_itself(tmp_path):
    data = rules_data()
    outcome(data, "B3.manipulation")["tier"] = "prohibited"
    assert "$.branches[2].outcomes[0]" in rejected(tmp_path, data)


def test_yaml_that_does_not_parse_is_rejected(tmp_path):
    path = tmp_path / "rules.yaml"
    path.write_text("meta: [unclosed", encoding="utf-8")
    with pytest.raises(RulesError, match="not valid YAML"):
        load_rules(path)


def test_rules_file_is_plain_yaml_without_anchors_or_tags():
    text = DEFAULT_RULES.read_text(encoding="utf-8")
    events = list(yaml.parse(text))
    assert not any(getattr(event, "anchor", None) for event in events)
    assert not any(getattr(event, "tag", None) for event in events)
