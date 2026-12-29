# ch16: Property Listing Assistant with a Supervisor and Specialists

A real-estate listing assistant. A supervisor agent coordinates four specialists (photos, pricing, legal disclosure,
marketing) to turn facts and photos into a listing draft. Every sentence of the draft records which specialist
wrote it. The draft stops at `draft_ready`: only the owning realtor can approve it, and only an approved listing
can be published. Copy is screened for fair-housing risky phrases, and a failing draft is replaced by neutral,
facts-only copy.

## Architecture and flow diagrams

Short forms. Full diagrams with notes are in [docs/architecture.md](docs/architecture.md), [docs/request-flow.md](docs/request-flow.md), [docs/agentic-flow.md](docs/agentic-flow.md) and [docs/mcp-agent-invocations.md](docs/mcp-agent-invocations.md).

Components:

```mermaid
flowchart LR
    Realtor["Realtor (X-Realtor-Id)"] --> API["app/main.py FastAPI"]
    API --> Supervisor["app/agent.py ListingSupervisor (LangGraph)"]
    Supervisor --> Tools["app/tools.py specialists' tools"]
    Tools --> Store["app/store.py Store"]
```

Request flow:

```mermaid
sequenceDiagram
    participant Client as Realtor client
    participant API as app/main.py
    participant Sup as ListingSupervisor
    Client->>API: POST /v1/listings
    API->>Sup: create_listing
    Sup-->>API: listing with draft (draft_ready)
    API-->>Client: 201 ListingOut
```

Agentic flow:

```mermaid
stateDiagram-v2
    [*] --> Supervisor
    Supervisor --> Specialist: next not run
    Specialist --> Supervisor
    Supervisor --> Assemble: all done
    Assemble --> DraftReady
    DraftReady --> Approved: realtor approves
    Approved --> Published: realtor publishes
```

MCP and tool invocations:

```mermaid
sequenceDiagram
    participant Spec as Specialist node
    participant MCP as app/mcp_server.py (FastMCP)
    participant Tools as app/tools.py
    Spec->>Tools: applicable_rules, comparable_sales, screen_copy
    MCP->>Tools: disclosure.rules, comparables.search
```

## Architecture

- `app/agent.py`: the supervisor as a LangGraph `StateGraph`:
  `supervisor -> photos | pricing | disclosure | marketing -> supervisor ... -> assemble -> END`.
  The supervisor picks the next specialist that has not run yet. Specialists write results into the listing
  record and never publish. The graph is used because the workflow has several steps and an approval gate.
- `app/tools.py`: plain-Python tools (`get_realtor`, `get_listing`, `save_listing`, `rules_for_state`,
  `applicable_rules`, `comparable_sales`, `price_range`, `screen_copy`, `approve_listing`, `publish_listing`).
  The supervisor graph, REST API and MCP server all call them. Approval and publishing check ownership.
- `app/llm.py`: specialist model adapter. `OfflineModel` is deterministic (keyword rules on a photo hint, and a
  copy template). `BedrockModel` calls a Bedrock model only when `LISTING_MODEL_PROVIDER=bedrock`.
- `app/store.py`: `MemoryStore` for tests, `PostgresStore` (one `records` table, JSONB) for compose.
- `app/mcp_server.py`: MCP server (FastMCP), read-only. Drafting and approval stay on the REST API, where the
  realtor's identity is checked.
- `app/main.py`: FastAPI app. The realtor comes from the `X-Realtor-Id` header. A missing header returns 401.

```
realtor -> FastAPI (X-Realtor-Id) -> ListingSupervisor (LangGraph)
                                       supervisor -> photos | pricing | disclosure | marketing -> assemble
                                       -> tools -> store (Postgres)
MCP client -> mcp_server (read-only) -> same tools
```

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health/live` | Liveness |
| GET | `/health/ready` | Readiness, model provider and store in use |
| GET | `/v1/disclosure-rules` | Disclosure rules for a state, with their sources |
| POST | `/v1/listings` | Create a listing draft from facts and up to 20 photos (201); 422 above 20 photos |
| GET | `/v1/listings/{listing_id}` | Draft with per-sentence sources; 404 for another realtor's listing |
| GET | `/v1/listings/{listing_id}/disclosures` | Disclosure rules applied to this listing |
| POST | `/v1/listings/{listing_id}/approve` | The owning realtor approves a ready draft |
| POST | `/v1/listings/{listing_id}/publish` | Publish an approved listing (status only; no portal is called) |

Swagger UI: `/docs`. OpenAPI: `/openapi.json`. Errors use `{"code", "message"}`.

## MCP tools (read-only)

- `disclosure.rules(state, ...)`: disclosure rules for a state.
- `comparables.search(state, bedrooms, ...)`: comparable sales for a state and bedroom count.

## Run with Docker Compose

```
docker compose up --build
curl http://localhost:19016/health/live
open http://localhost:19016/docs
```

Ports: API `19016`, Postgres (pgvector) `25016`. The demo database password is local-only.

## Tests

```
python -m pytest -q tests/unit --cov=app --cov-report=term
```

Measured in this pass: **36 passed**, line coverage **91%** of `app/` (414 statements, 39 missed). The figure
includes the Bedrock and PostgresStore branches, which no offline test runs.

Tests cover: rule filtering by state and trigger; comparables and price range; fair-housing screening; the
supervisor calling each specialist once; no photos means no photo specialist; unknown state and missing facts
refused; approval and publishing only by the owning realtor; the API (401, 422 for more than 20 photos, 404 across
realtors, publish refused until approved, OpenAPI); and the MCP tool list.

Acceptance criteria covered offline:
- `test_all_required_disclosures_for_the_test_states_are_present`: checked against the rules table.
- `test_no_listing_publishes_without_realtor_approval` and `test_the_agent_itself_never_approves_or_publishes`.
- `test_photo_labels_are_correct_for_at_least_85_percent_of_100_photos`: 100 synthetic photo hints scored by the
  rule-based labeller. This checks the rules and the pipeline, not accuracy on real photos.
- `test_a_draft_is_produced_in_under_90_seconds`: timed on the offline models.

## Not exercised

- No test calls AWS. `BedrockModel` runs only when `LISTING_MODEL_PROVIDER=bedrock` with AWS credentials.
- Stand-ins only, no AWS calls: Amazon DynamoDB (PostgreSQL store), an Amazon Bedrock Knowledge Bases stand-in
  (rules table), an AWS Lambda stand-in (comparables), and no Amazon Rekognition (photo labels come from the
  offline rules). Amazon Bedrock multi-agent collaboration is not used; the LangGraph graph runs in-process.
- Not measured on real data: photo-label accuracy on 100 real photos, and draft latency under real model calls.
- Real portal publishing, AWS deployment (infrastructure as code) and dashboards are not part of this project.

## Docker check

Not run in this documentation pass. Run the commands in "Run with Docker Compose" to check it on your machine.
