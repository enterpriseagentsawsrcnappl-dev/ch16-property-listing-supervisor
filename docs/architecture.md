# Architecture: Property Listing Supervisor (ch16)

This diagram shows the REST routes, the LangGraph supervisor and its specialists, the screening and assembly helpers, and the store. The stores and rules tables are local stand-ins for DynamoDB and Bedrock Knowledge Bases, and the comparables lookup stands in for Lambda. The graph never publishes: only the owning realtor can approve a draft, and publishing records the status only.

```mermaid
flowchart LR
    Realtor["Realtor (X-Realtor-Id)"] --> API["app/main.py FastAPI routes"]
    API --> Supervisor["app/agent.py ListingSupervisor (LangGraph)"]
    Supervisor --> Specialists["photos, pricing, disclosure, marketing specialists"]
    Specialists --> Model["app/llm.py SpecialistModel (offline rules or Bedrock)"]
    Specialists --> Tools["app/tools.py rules, comparables, screen_copy"]
    API --> Decide["approve_listing and publish_listing"]
    Tools --> Store["app/store.py Store (PostgreSQL or in-memory)"]
    Decide --> Store
    MCP["app/mcp_server.py FastMCP tools (read-only)"] --> Tools
```
