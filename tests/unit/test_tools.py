import pytest

from app.tools import (
    applicable_rules, approve_listing, comparable_sales, price_range, publish_listing, rules_for_state,
    save_listing, screen_copy,
)


def test_rules_are_filtered_by_state_and_trigger(store):
    ds_old = [r["id"] for r in applicable_rules(store, "DS", {"year_built": 1950, "flood_zone": False})]
    assert ds_old == ["DS-GEN-01", "DS-LEAD-01"]
    assert [r["id"] for r in applicable_rules(store, "DS", {"year_built": 2001})] == ["DS-GEN-01"]


def test_rules_for_an_unknown_state_are_empty(store):
    assert rules_for_state(store, "ZZ") == []


def test_comparables_match_state_and_bedrooms(store):
    comps = comparable_sales(store, "DS", 3)
    assert {c["state"] for c in comps} == {"DS"} and all(abs(c["beds"] - 3) <= 1 for c in comps)


def test_price_range_uses_median_price_per_square_foot(store):
    comps = comparable_sales(store, "DS", 3)
    rng = price_range(comps, 1600)
    assert rng["low"] < rng["high"] and rng["comparables"]
    assert price_range([], 1600) is None


def test_copy_with_fair_housing_risky_phrases_is_flagged():
    assert screen_copy("A great home, family-friendly and quiet.") == ["family-friendly"]
    assert screen_copy("Bright kitchen and a large yard.") == []


def test_approval_and_publishing_need_the_owning_realtor(store):
    listing = save_listing(store, {"id": "L1", "realtor_id": "RLT-01", "status": "draft_ready", "approved_by": None})
    with pytest.raises(PermissionError):
        approve_listing(store, "L1", "RLT-02")
    approve_listing(store, "L1", "RLT-01")
    assert publish_listing(store, "L1", "RLT-01")["status"] == "published"


def test_publishing_an_unapproved_draft_is_refused(store):
    save_listing(store, {"id": "L2", "realtor_id": "RLT-01", "status": "draft_ready", "approved_by": None})
    with pytest.raises(ValueError):
        publish_listing(store, "L2", "RLT-01")


def test_approving_a_listing_that_is_not_ready_is_refused(store):
    save_listing(store, {"id": "L3", "realtor_id": "RLT-01", "status": "drafting", "approved_by": None})
    with pytest.raises(ValueError):
        approve_listing(store, "L3", "RLT-01")


def test_unknown_listing_is_a_key_error(store):
    with pytest.raises(KeyError):
        approve_listing(store, "NOPE", "RLT-01")
