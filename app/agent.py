"""Listing supervisor: a LangGraph supervisor that routes work to three specialists and assembles a draft.

Graph:  supervisor -> photos | pricing | disclosure | marketing -> supervisor ... -> assemble -> END
- The supervisor picks the next specialist that has not run yet. Specialists are plain functions that
  write their results into the listing record; they never publish.
- Every sentence in the draft records the specialist that produced it (`source`).
- Copy is screened for fair-housing risky phrases; a failing draft is replaced with neutral facts-only copy.
- The draft stops at `draft_ready`. Only the owning realtor can approve it, and publishing needs approval.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Callable, TypedDict

from langgraph.graph import END, StateGraph

from app.config import Settings
from app.llm import SpecialistModel
from app.store import Store
from app.tools import (
    applicable_rules, comparable_sales, get_realtor, get_listing, price_range, save_listing, screen_copy,
)

SPECIALISTS = ("photos", "pricing", "disclosure", "marketing")
REQUIRED_FACTS = ("address", "city", "state", "year_built", "beds", "baths", "sqft")


class SupervisorState(TypedDict):
    listing_id: str
    done: list[str]
    next: str


class ListingSupervisor:
    def __init__(self, store: Store, model: SpecialistModel, settings: Settings,
                 clock: Callable[[], float] = time.time) -> None:
        self._store = store
        self._model = model
        self._settings = settings
        self._clock = clock
        self._graph = self._build()

    def create_listing(self, realtor_id: str, facts: dict[str, Any], photos: list[dict[str, str]]) -> dict[str, Any]:
        if get_realtor(self._store, realtor_id) is None:
            raise PermissionError("unknown realtor")
        missing = [k for k in REQUIRED_FACTS if facts.get(k) in (None, "")]
        if missing:
            raise ValueError(f"missing facts: {', '.join(missing)}")
        if len(photos) > self._settings.max_photos:
            raise ValueError(f"at most {self._settings.max_photos} photos are allowed")
        listing = save_listing(self._store, {"id": str(uuid.uuid4()), "realtor_id": realtor_id, "facts": facts,
                                             "photos": [], "pricing": None, "disclosures": [], "marketing": None,
                                             "screening": [], "draft": [], "status": "drafting", "approved_by": None,
                                             "input_photos": photos, "trace": []})
        return self.run(listing["id"])

    def run(self, listing_id: str) -> dict[str, Any]:
        if get_listing(self._store, listing_id) is None:
            raise KeyError("listing not found")
        if not applicable_rules_exist(self._store, get_listing(self._store, listing_id)["facts"]["state"]):
            raise ValueError("no disclosure rules for this state; drafting is refused")
        self._graph.invoke({"listing_id": listing_id, "done": [], "next": ""})
        return get_listing(self._store, listing_id)  # type: ignore[return-value]

    # --- graph ---

    def _build(self):
        builder = StateGraph(SupervisorState)
        builder.add_node("supervisor", self._supervisor)
        builder.add_node("photos", self._photos)
        builder.add_node("pricing", self._pricing)
        builder.add_node("disclosure", self._disclosure)
        builder.add_node("marketing", self._marketing)
        builder.add_node("assemble", self._assemble)
        builder.set_entry_point("supervisor")
        builder.add_conditional_edges("supervisor", lambda s: s["next"],
                                      {**{name: name for name in SPECIALISTS}, "assemble": "assemble"})
        for name in SPECIALISTS:
            builder.add_edge(name, "supervisor")
        builder.add_edge("assemble", END)
        return builder.compile()

    def _supervisor(self, state: SupervisorState) -> dict[str, Any]:
        listing = get_listing(self._store, state["listing_id"])
        required = [name for name in SPECIALISTS if name != "photos" or listing["input_photos"]]
        remaining = [name for name in required if name not in state["done"]]
        return {"next": remaining[0] if remaining else "assemble"}

    def _trace(self, listing: dict[str, Any], step: str) -> None:
        listing["trace"].append(step)

    def _photos(self, state: SupervisorState) -> dict[str, Any]:
        listing = get_listing(self._store, state["listing_id"])
        labelled = []
        for photo in listing["input_photos"]:
            label, confidence = self._model.label_photo(photo["hint"])
            labelled.append({"photo_id": photo["photo_id"], "label": label, "confidence": round(confidence, 2)})
        listing["photos"] = labelled
        self._trace(listing, f"photos:{len(labelled)}")
        save_listing(self._store, listing)
        return {"done": state["done"] + ["photos"]}

    def _pricing(self, state: SupervisorState) -> dict[str, Any]:
        listing = get_listing(self._store, state["listing_id"])
        facts = listing["facts"]
        comps = comparable_sales(self._store, facts["state"], int(facts["beds"]))
        listing["pricing"] = price_range(comps, int(facts["sqft"]))
        self._trace(listing, f"pricing:{len(comps)}")
        save_listing(self._store, listing)
        return {"done": state["done"] + ["pricing"]}

    def _disclosure(self, state: SupervisorState) -> dict[str, Any]:
        listing = get_listing(self._store, state["listing_id"])
        rules = applicable_rules(self._store, listing["facts"]["state"], listing["facts"])
        listing["disclosures"] = [{"id": r["id"], "text": r["text"], "source": r["source"]} for r in rules]
        self._trace(listing, f"disclosure:{len(rules)}")
        save_listing(self._store, listing)
        return {"done": state["done"] + ["disclosure"]}

    def _marketing(self, state: SupervisorState) -> dict[str, Any]:
        listing = get_listing(self._store, state["listing_id"])
        facts = listing["facts"]
        copy = self._model.copy(facts)
        violations = screen_copy(copy)
        if violations:
            copy = (f"A {facts['beds']}-bedroom, {facts['baths']}-bath home in {facts['city']}. "
                    "Details are available from the listing agent.")
            self._trace(listing, "marketing:screened")
        listing["screening"] = violations
        listing["marketing"] = copy
        save_listing(self._store, listing)
        return {"done": state["done"] + ["marketing"]}

    def _assemble(self, state: SupervisorState) -> dict[str, Any]:
        listing = get_listing(self._store, state["listing_id"])
        facts = listing["facts"]
        sentences = [{"text": f"{facts['address']}, {facts['city']}, {facts['state']}: {facts['beds']} bed, "
                              f"{facts['baths']} bath, {facts['sqft']} sq ft, built {facts['year_built']}.",
                      "source": "facts"}]
        if listing["photos"]:
            labels = ", ".join(sorted({p["label"] for p in listing["photos"]}))
            count = len(listing["photos"])
            sentences.append({"text": f"{count} photo{'s' if count != 1 else ''} show: {labels}.", "source": "photos"})
        if listing["pricing"]:
            p = listing["pricing"]
            sentences.append({"text": f"Comparable sales suggest a list price between ${p['low']:,.0f} and "
                                      f"${p['high']:,.0f}.", "source": "pricing"})
        else:
            sentences.append({"text": "No comparable sales were found, so no price range is suggested.", "source": "pricing"})
        sentences += [{"text": f"{d['text']} ({d['id']})", "source": "disclosure"} for d in listing["disclosures"]]
        if listing["marketing"]:
            sentences.append({"text": listing["marketing"], "source": "marketing"})
        listing["draft"] = sentences
        listing["status"] = "draft_ready"
        self._trace(listing, "assembled")
        save_listing(self._store, listing)
        return {"done": state["done"]}


def applicable_rules_exist(store: Store, state: str) -> bool:
    return any(r["state"] == state for r in store.list("disclosure_rule"))
