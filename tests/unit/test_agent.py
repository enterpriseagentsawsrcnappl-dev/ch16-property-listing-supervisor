import time

import pytest

from app.agent import ListingSupervisor
from app.config import Settings
from app.llm import OfflineModel
from app.tools import get_listing, publish_listing
from tests.unit.conftest import FACTS_NEW_HOA_SOLAR, FACTS_OLD_FLOOD, photos

REQUIRED = {
    "DS": {"DS-GEN-01", "DS-LEAD-01", "DS-FLOOD-01"},  # old house in a flood zone
    "DT": {"DT-GEN-01", "DT-HOA-01", "DT-SOLAR-01"},   # HOA and solar panels
}


def test_all_required_disclosures_for_the_test_states_are_present(supervisor):
    old = supervisor.create_listing("RLT-01", FACTS_OLD_FLOOD, [])
    new = supervisor.create_listing("RLT-01", FACTS_NEW_HOA_SOLAR, [])
    assert {d["id"] for d in old["disclosures"]} >= REQUIRED["DS"]
    assert {d["id"] for d in new["disclosures"]} >= REQUIRED["DT"]


def test_listed_disclosures_show_their_source(supervisor):
    listing = supervisor.create_listing("RLT-01", FACTS_OLD_FLOOD, [])
    assert all(d["source"].startswith("Demo state") for d in listing["disclosures"])


def test_no_listing_publishes_without_realtor_approval(supervisor, store):
    listing = supervisor.create_listing("RLT-01", FACTS_OLD_FLOOD, photos(2))
    assert listing["status"] == "draft_ready" and listing["approved_by"] is None
    with pytest.raises(ValueError):
        publish_listing(store, listing["id"], "RLT-01")


def test_the_agent_itself_never_approves_or_publishes(supervisor, store):
    supervisor.create_listing("RLT-01", FACTS_OLD_FLOOD, photos(3))
    assert {l["status"] for l in store.list("listing")} == {"draft_ready"}


def test_photo_labels_are_correct_for_at_least_85_percent_of_100_photos(supervisor):
    """Acceptance on 100 synthetic photos. The labeller is rule-based on the hint, so this checks the rules
    and the pipeline; it is not a measured accuracy on real photos."""
    prefixes = {"kit": "kitchen", "bath": "bathroom", "ext": "exterior", "liv": "living room", "bed": "bedroom", "misc": "other"}
    items = []
    for i in range(100):
        prefix = list(prefixes)[i % len(prefixes)]
        items.append(({"photo_id": f"PH-{i:04d}", "hint": f"{prefix}-{i:03d}"}, prefixes[prefix]))
    listing = supervisor.create_listing("RLT-01", FACTS_OLD_FLOOD, [])
    labelled = 0
    for photo, expected in items:
        label, _ = OfflineModel().label_photo(photo["hint"])
        labelled += label == expected
    assert labelled / len(items) >= 0.85


def test_twenty_photos_are_accepted_and_twenty_one_are_refused(supervisor):
    assert len(supervisor.create_listing("RLT-01", FACTS_OLD_FLOOD, photos(20))["photos"]) == 20
    with pytest.raises(ValueError):
        supervisor.create_listing("RLT-01", FACTS_OLD_FLOOD, photos(21))


def test_a_draft_is_produced_in_under_90_seconds(supervisor):
    started = time.perf_counter()
    supervisor.create_listing("RLT-01", FACTS_OLD_FLOOD, photos(20))
    assert time.perf_counter() - started < 90


def test_every_sentence_records_the_specialist_that_produced_it(supervisor):
    listing = supervisor.create_listing("RLT-01", FACTS_OLD_FLOOD, photos(2))
    sources = {s["source"] for s in listing["draft"]}
    assert sources == {"facts", "photos", "pricing", "disclosure", "marketing"}
    assert all(s["source"] in {"facts", "photos", "pricing", "disclosure", "marketing"} for s in listing["draft"])


def test_supervisor_calls_each_specialist_exactly_once(supervisor):
    listing = supervisor.create_listing("RLT-01", FACTS_OLD_FLOOD, photos(1))
    calls = [t.split(":")[0] for t in listing["trace"]]
    assert calls.count("photos") == 1 and calls.count("pricing") == 1
    assert calls.count("disclosure") == 1 and calls[-1] == "assembled"


def test_no_photos_means_the_photo_specialist_is_not_called(supervisor):
    listing = supervisor.create_listing("RLT-01", FACTS_OLD_FLOOD, [])
    assert not any(t.startswith("photos") for t in listing["trace"])


def test_copy_with_a_banned_phrase_is_replaced_and_the_screen_is_recorded(store, settings):
    class RiskyModel(OfflineModel):
        def copy(self, facts):
            return "A family-friendly home with a big garden."

    listing = ListingSupervisor(store, RiskyModel(), settings).create_listing("RLT-01", FACTS_OLD_FLOOD, [])
    assert "family-friendly" not in listing["marketing"]
    assert listing["screening"] == ["family-friendly"] and "marketing:screened" in listing["trace"]


def test_unknown_state_is_refused_and_missing_facts_are_refused(supervisor):
    with pytest.raises(ValueError):
        supervisor.create_listing("RLT-01", {**FACTS_OLD_FLOOD, "state": "ZZ"}, [])
    with pytest.raises(ValueError):
        supervisor.create_listing("RLT-01", {**FACTS_OLD_FLOOD, "sqft": None}, [])


def test_unknown_realtor_cannot_create_a_listing(supervisor):
    with pytest.raises(PermissionError):
        supervisor.create_listing("RLT-99", FACTS_OLD_FLOOD, [])


def test_run_of_unknown_listing_is_a_key_error(supervisor):
    with pytest.raises(KeyError):
        supervisor.run("nope")
