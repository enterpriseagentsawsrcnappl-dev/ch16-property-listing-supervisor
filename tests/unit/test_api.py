import pytest
from fastapi.testclient import TestClient

from app import main
from app.agent import ListingSupervisor
from app.config import Settings
from app.llm import OfflineModel
from app.seed import seed
from app.store import MemoryStore
from tests.unit.conftest import FACTS_OLD_FLOOD, photos

RLT1 = {"X-Realtor-Id": "RLT-01"}
RLT2 = {"X-Realtor-Id": "RLT-02"}


@pytest.fixture
def client():
    store = MemoryStore()
    seed(store)
    settings = Settings()
    main._state.update(store=store, supervisor=ListingSupervisor(store, OfflineModel(), settings))
    return TestClient(main.app)


def create(client, photo_count=2, headers=RLT1):
    return client.post("/v1/listings", json={"facts": FACTS_OLD_FLOOD, "photos": photos(photo_count)}, headers=headers)


def test_health(client):
    assert client.get("/health/live").json() == {"status": "ok"}


def test_create_returns_a_draft_with_sources(client):
    r = create(client)
    body = r.json()
    assert r.status_code == 201 and body["status"] == "draft_ready"
    assert {s["source"] for s in body["draft"]} >= {"facts", "disclosure", "pricing"}


def test_missing_realtor_header_is_unauthenticated(client):
    assert create(client, headers={}).status_code == 401


def test_more_than_twenty_photos_is_rejected_with_422(client):
    assert create(client, photo_count=21).status_code == 422


def test_invalid_facts_are_rejected_with_422(client):
    bad = {"facts": {**FACTS_OLD_FLOOD, "year_built": 1200}, "photos": []}
    assert client.post("/v1/listings", json=bad, headers=RLT1).status_code == 422


def test_unknown_state_is_rejected_with_422(client):
    bad = {"facts": {**FACTS_OLD_FLOOD, "state": "ZZ"}, "photos": []}
    r = client.post("/v1/listings", json=bad, headers=RLT1)
    assert r.status_code == 422 and r.json()["code"] == "invalid_listing"


def test_another_realtors_listing_is_not_found(client):
    lid = create(client).json()["id"]
    assert client.get(f"/v1/listings/{lid}", headers=RLT2).status_code == 404
    assert client.get(f"/v1/listings/{lid}", headers=RLT1).status_code == 200


def test_publish_is_refused_until_approved_then_succeeds(client):
    lid = create(client).json()["id"]
    assert client.post(f"/v1/listings/{lid}/publish", headers=RLT1).status_code == 409
    assert client.post(f"/v1/listings/{lid}/approve", headers=RLT2).status_code == 404
    approved = client.post(f"/v1/listings/{lid}/approve", headers=RLT1).json()
    assert approved["status"] == "approved" and approved["approved_by"] == "RLT-01"
    assert client.post(f"/v1/listings/{lid}/publish", headers=RLT1).json()["status"] == "published"


def test_disclosures_endpoint_lists_rules_with_sources(client):
    lid = create(client).json()["id"]
    rows = client.get(f"/v1/listings/{lid}/disclosures", headers=RLT1).json()
    assert {r["id"] for r in rows} >= {"DS-GEN-01", "DS-LEAD-01", "DS-FLOOD-01"} and all(r["source"] for r in rows)


def test_rules_endpoint_by_state(client):
    assert len(client.get("/v1/disclosure-rules", params={"state": "DT"}).json()) == 3


def test_openapi_documents_every_route(client):
    spec = client.get("/openapi.json").json()
    for path in ("/v1/listings", "/v1/listings/{listing_id}", "/v1/listings/{listing_id}/approve",
                 "/v1/listings/{listing_id}/publish", "/v1/disclosure-rules", "/v1/listings/{listing_id}/disclosures"):
        assert path in spec["paths"]
        assert "summary" in next(iter(spec["paths"][path].values()))
