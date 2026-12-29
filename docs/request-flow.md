# Request Flow: Create a Listing Draft (ch16)

This sequence follows `POST /v1/listings` from the realtor's request through the supervisor graph, where each specialist writes its part of the listing and the assembler builds a sourced draft. The draft stops at draft_ready, and the response returns the listing with every sentence tagged by its source. Approval and publishing are separate requests that the same realtor must make.

```mermaid
sequenceDiagram
    participant Client as Realtor client
    participant API as app/main.py
    participant Sup as ListingSupervisor
    participant Spec as Specialists
    participant Tools as app/tools.py
    participant Store as Store
    Client->>API: POST /v1/listings with X-Realtor-Id
    API->>Tools: get_realtor (verify header)
    API->>Sup: create_listing (facts, photos)
    Sup->>Store: save listing (drafting)
    Sup->>Sup: run graph
    loop each specialist not yet run
        Sup->>Spec: next specialist
        Spec->>Tools: label photos, price range, rules, screen copy
        Spec->>Store: write results into listing
    end
    Sup->>Spec: assemble sourced draft
    Spec->>Store: status draft_ready
    API-->>Client: 201 ListingOut with draft sentences
    Client->>API: POST /v1/listings/listing_id/approve
    API->>Store: status approved (owning realtor only)
```
