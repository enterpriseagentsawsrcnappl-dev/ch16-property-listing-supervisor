"""Tools for the listing supervisor. Plain Python; the supervisor graph, REST API and MCP server all use them.

Side effects live here only: the listing draft (DynamoDB stand-in), the disclosure rules (Knowledge Base stand-in),
comparables (Lambda stand-in), approval and publishing. A listing is published only by the realtor who owns it,
and only after that realtor has approved the draft.
"""

from __future__ import annotations

import re
import statistics
from typing import Any

from app.store import Store

# Phrases that screen out buyers or describe people rather than the property (fair-housing style risk).
BANNED_PHRASES = ("family-friendly", "no children", "adults only", "perfect for singles", "exclusive neighborhood",
                  "ideal for couples only", "christian", "safe for families")
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")


def mask_sensitive(text: str) -> str:
    return EMAIL_RE.sub("[contact masked]", text)


def get_realtor(store: Store, realtor_id: str) -> dict[str, Any] | None:
    return store.get("realtor", realtor_id)


def get_listing(store: Store, listing_id: str) -> dict[str, Any] | None:
    return store.get("listing", listing_id)


def save_listing(store: Store, listing: dict[str, Any]) -> dict[str, Any]:
    return store.put("listing", listing)


def rules_for_state(store: Store, state: str) -> list[dict[str, Any]]:
    return [r for r in store.list("disclosure_rule") if r["state"] == state]


def applicable_rules(store: Store, state: str, facts: dict[str, Any]) -> list[dict[str, Any]]:
    """Rules whose trigger holds for the facts. Every 'always' rule for the state applies."""
    triggers = {
        "always": lambda f: True,
        "built_before_1978": lambda f: int(f.get("year_built", 9999)) < 1978,
        "flood_zone": lambda f: bool(f.get("flood_zone")),
        "hoa": lambda f: bool(f.get("hoa")),
        "solar_panels": lambda f: bool(f.get("solar_panels")),
    }
    return [r for r in rules_for_state(store, state) if triggers.get(r["trigger"], lambda f: False)(facts)]


def comparable_sales(store: Store, state: str, beds: int) -> list[dict[str, Any]]:
    return [c for c in store.list("comparable") if c["state"] == state and abs(c["beds"] - beds) <= 1]


def price_range(comps: list[dict[str, Any]], sqft: int) -> dict[str, Any] | None:
    """Median price per square foot of the comparables, applied to the subject's square footage, +/- 5%."""
    if not comps:
        return None
    per_sqft = statistics.median(c["sale_price"] / c["sqft"] for c in comps)
    estimate = per_sqft * sqft
    return {"low": round(estimate * 0.95, -3), "high": round(estimate * 1.05, -3),
            "comparables": [c["id"] for c in comps]}


def screen_copy(text: str) -> list[str]:
    lowered = text.lower()
    return [phrase for phrase in BANNED_PHRASES if phrase in lowered]


def approve_listing(store: Store, listing_id: str, realtor_id: str) -> dict[str, Any]:
    listing = _owned(store, listing_id, realtor_id)
    if listing["status"] != "draft_ready":
        raise ValueError(f"listing is {listing['status']}; only a ready draft can be approved")
    listing.update({"status": "approved", "approved_by": realtor_id})
    return store.put("listing", listing)


def publish_listing(store: Store, listing_id: str, realtor_id: str) -> dict[str, Any]:
    """Publish only an approved draft. This records the status; it does not post to any listing portal."""
    listing = _owned(store, listing_id, realtor_id)
    if listing["status"] != "approved" or listing.get("approved_by") != realtor_id:
        raise ValueError("a listing can be published only after its realtor approves the draft")
    listing["status"] = "published"
    return store.put("listing", listing)


def _owned(store: Store, listing_id: str, realtor_id: str) -> dict[str, Any]:
    listing = store.get("listing", listing_id)
    if listing is None:
        raise KeyError("listing not found")
    if listing["realtor_id"] != realtor_id:
        raise PermissionError("only the listing's realtor can decide on it")
    return listing
