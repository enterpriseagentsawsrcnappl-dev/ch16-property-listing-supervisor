"""HTTP API for the property listing supervisor. Swagger UI at /docs, OpenAPI at /openapi.json.

Every listing call names the realtor in the X-Realtor-Id header (set by the agency's identity).
Listings belonging to another realtor return 404, so their existence is not revealed.
"""

from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import mcp_server
from app import tools as listing_tools
from app.agent import ListingSupervisor
from app.config import Settings, get_settings
from app.llm import build_model
from app.seed import seed
from app.store import Store, build_store

app = FastAPI(
    title="Property Listing Assistant with Supervisor and Specialists (ch16)",
    version="0.1.0",
    description="A supervisor routes photo labelling, pricing, disclosure and marketing work to specialists and "
                "assembles a draft. Each sentence names its source. Only the owning realtor can approve and publish. "
                "PRD: PRD-CH16-PROPERTY-LISTING-SUPERVISOR.",
)


class FactsIn(BaseModel):
    address: str = Field(min_length=3, max_length=120, examples=["100 Demo Street"])
    city: str = Field(min_length=2, max_length=60, examples=["Demo City"])
    state: str = Field(min_length=2, max_length=2, examples=["DS"])
    year_built: int = Field(ge=1800, le=2100)
    beds: int = Field(ge=0, le=20)
    baths: int = Field(ge=0, le=20)
    sqft: int = Field(ge=100, le=20000)
    flood_zone: bool = False
    hoa: bool = False
    solar_panels: bool = False


class PhotoIn(BaseModel):
    photo_id: str = Field(min_length=3, max_length=40, examples=["PH-0001"])
    hint: str = Field(min_length=1, max_length=40, description="Synthetic hint used by the labeller.", examples=["kit-01"])


class ListingIn(BaseModel):
    facts: FactsIn
    photos: list[PhotoIn] = Field(default_factory=list, max_length=20, description="Up to 20 photos.")


class SentenceOut(BaseModel):
    text: str
    source: str = Field(description="The specialist that produced the sentence: facts, photos, pricing, disclosure or marketing.")


class PhotoLabelOut(BaseModel):
    photo_id: str
    label: str
    confidence: float


class PricingOut(BaseModel):
    low: float
    high: float
    comparables: list[str]


class DisclosureOut(BaseModel):
    id: str
    text: str
    source: str


class ListingOut(BaseModel):
    id: str
    realtor_id: str
    status: str = Field(description="drafting, draft_ready, approved or published")
    draft: list[SentenceOut]
    photos: list[PhotoLabelOut]
    pricing: PricingOut | None
    disclosures: list[DisclosureOut]
    screening: list[str]
    approved_by: str | None
    trace: list[str]


class ErrorOut(BaseModel):
    code: str
    message: str


_state: dict[str, Any] = {}


def get_store() -> Store:
    return _state["store"]


def get_supervisor() -> ListingSupervisor:
    return _state["supervisor"]


def get_realtor_id(request: Request) -> str:
    realtor_id = request.headers.get("X-Realtor-Id")
    if not realtor_id:
        raise HTTPException(status_code=401, detail={"code": "unauthenticated", "message": "X-Realtor-Id header is required"})
    if listing_tools.get_realtor(get_store(), realtor_id) is None:
        raise HTTPException(status_code=401, detail={"code": "unauthenticated", "message": "unknown realtor"})
    return realtor_id


def _out(listing: dict[str, Any]) -> ListingOut:
    return ListingOut(id=listing["id"], realtor_id=listing["realtor_id"], status=listing["status"],
                      draft=[SentenceOut(**s) for s in listing["draft"]],
                      photos=[PhotoLabelOut(**p) for p in listing["photos"]],
                      pricing=PricingOut(**listing["pricing"]) if listing["pricing"] else None,
                      disclosures=[DisclosureOut(**d) for d in listing["disclosures"]],
                      screening=listing["screening"], approved_by=listing["approved_by"], trace=listing["trace"])


def _owned_listing(listing_id: str, realtor_id: str) -> dict[str, Any]:
    listing = listing_tools.get_listing(get_store(), listing_id)
    if listing is None or listing["realtor_id"] != realtor_id:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "listing not found"})
    return listing


@app.on_event("startup")
def startup() -> None:
    settings: Settings = get_settings()
    store = build_store(settings.database_url)
    seed(store)
    _state["store"] = store
    _state["supervisor"] = ListingSupervisor(store, build_model(settings), settings)
    mcp_server.bind_store(store)


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content=detail)


@app.get("/health/live", tags=["health"], summary="Liveness probe")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"], summary="Readiness probe")
def ready() -> dict[str, Any]:
    settings = get_settings()
    return {"status": "ok", "model": settings.model_provider, "store": "postgres" if settings.database_url else "memory"}


@app.get("/v1/disclosure-rules", response_model=list[DisclosureOut], tags=["rules"],
         summary="Disclosure rules for a state, with their sources")
def rules(state: str, store: Store = Depends(get_store)) -> list[DisclosureOut]:
    return [DisclosureOut(id=r["id"], text=r["text"], source=r["source"]) for r in listing_tools.rules_for_state(store, state)]


@app.post("/v1/listings", response_model=ListingOut, status_code=201, tags=["listings"],
          summary="Create a listing draft from facts and up to 20 photos",
          responses={401: {"model": ErrorOut}, 422: {"model": ErrorOut}})
def create_listing(body: ListingIn, realtor_id: str = Depends(get_realtor_id)) -> ListingOut:
    try:
        listing = get_supervisor().create_listing(realtor_id, body.facts.model_dump(), [p.model_dump() for p in body.photos])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_listing", "message": str(exc)})
    return _out(listing)


@app.get("/v1/listings/{listing_id}", response_model=ListingOut, tags=["listings"],
         summary="A listing draft with per-sentence sources", responses={401: {"model": ErrorOut}, 404: {"model": ErrorOut}})
def get_listing(listing_id: str, realtor_id: str = Depends(get_realtor_id)) -> ListingOut:
    return _out(_owned_listing(listing_id, realtor_id))


@app.get("/v1/listings/{listing_id}/disclosures", response_model=list[DisclosureOut], tags=["listings"],
         summary="Disclosure rules applied to this listing", responses={401: {"model": ErrorOut}, 404: {"model": ErrorOut}})
def listing_disclosures(listing_id: str, realtor_id: str = Depends(get_realtor_id)) -> list[DisclosureOut]:
    return [DisclosureOut(**d) for d in _owned_listing(listing_id, realtor_id)["disclosures"]]


@app.post("/v1/listings/{listing_id}/approve", response_model=ListingOut, tags=["listings"],
          summary="The owning realtor approves a ready draft",
          responses={401: {"model": ErrorOut}, 404: {"model": ErrorOut}, 409: {"model": ErrorOut}})
def approve(listing_id: str, realtor_id: str = Depends(get_realtor_id)) -> ListingOut:
    _owned_listing(listing_id, realtor_id)
    try:
        return _out(listing_tools.approve_listing(get_store(), listing_id, realtor_id))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail={"code": "not_ready", "message": str(exc)})


@app.post("/v1/listings/{listing_id}/publish", response_model=ListingOut, tags=["listings"],
          summary="Publish an approved listing (status only; no portal is called)",
          responses={401: {"model": ErrorOut}, 404: {"model": ErrorOut}, 409: {"model": ErrorOut}})
def publish(listing_id: str, realtor_id: str = Depends(get_realtor_id)) -> ListingOut:
    _owned_listing(listing_id, realtor_id)
    try:
        return _out(listing_tools.publish_listing(get_store(), listing_id, realtor_id))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail={"code": "not_approved", "message": str(exc)})
