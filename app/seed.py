"""Demo data: synthetic realtors, disclosure rules (illustrative, not legal advice), comparables. No real addresses or owners."""

from __future__ import annotations

from app.store import Store

REALTORS = [
    {"id": "RLT-01", "name": "Test Realtor One"},
    {"id": "RLT-02", "name": "Test Realtor Two"},
]

# Illustrative rules for two demo states. A rule applies when its trigger holds for the listing facts.
DISCLOSURE_RULES = [
    {"id": "DS-GEN-01", "state": "DS", "trigger": "always", "text": "The property is offered subject to the seller's disclosure statement.",
     "source": "Demo state DS handbook, section 2.1"},
    {"id": "DS-LEAD-01", "state": "DS", "trigger": "built_before_1978", "text": "This home was built before 1978 and may contain lead-based paint. The lead disclosure is attached.",
     "source": "Demo state DS handbook, section 3.4"},
    {"id": "DS-FLOOD-01", "state": "DS", "trigger": "flood_zone", "text": "The property is in a mapped flood zone.",
     "source": "Demo state DS handbook, section 4.2"},
    {"id": "DT-GEN-01", "state": "DT", "trigger": "always", "text": "Listing information is believed reliable but is not guaranteed.",
     "source": "Demo state DT rules, section 1.2"},
    {"id": "DT-HOA-01", "state": "DT", "trigger": "hoa", "text": "Mandatory HOA dues apply. See the HOA disclosure packet.",
     "source": "Demo state DT rules, section 5.1"},
    {"id": "DT-SOLAR-01", "state": "DT", "trigger": "solar_panels", "text": "Solar panels may be leased. Confirm the lease terms before offering.",
     "source": "Demo state DT rules, section 6.3"},
]

COMPARABLES = [
    {"id": "CMP-DS-1", "state": "DS", "beds": 3, "sqft": 1500, "sale_price": 450000},
    {"id": "CMP-DS-2", "state": "DS", "beds": 3, "sqft": 1700, "sale_price": 495000},
    {"id": "CMP-DS-3", "state": "DS", "beds": 4, "sqft": 2000, "sale_price": 610000},
    {"id": "CMP-DS-4", "state": "DS", "beds": 2, "sqft": 1100, "sale_price": 340000},
    {"id": "CMP-DT-1", "state": "DT", "beds": 3, "sqft": 1400, "sale_price": 380000},
    {"id": "CMP-DT-2", "state": "DT", "beds": 4, "sqft": 1900, "sale_price": 520000},
    {"id": "CMP-DT-3", "state": "DT", "beds": 3, "sqft": 1600, "sale_price": 405000},
    {"id": "CMP-DT-4", "state": "DT", "beds": 2, "sqft": 1000, "sale_price": 290000},
]


def seed(store: Store) -> None:
    if store.list("realtor"):
        return
    for realtor in REALTORS:
        store.put("realtor", realtor)
    for rule in DISCLOSURE_RULES:
        store.put("disclosure_rule", rule)
    for comp in COMPARABLES:
        store.put("comparable", comp)
