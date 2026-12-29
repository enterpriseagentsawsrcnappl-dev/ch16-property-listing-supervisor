# MCP and Tool Invocations (ch16)

This sequence shows how the specialists call the local rule, comparables and screening tools, and how an MCP client reads the same data through the FastMCP server. The MCP server is read-only and exposes disclosure rules and comparable sales only. Approval and publishing are not reachable through MCP, and the REST routes enforce the owning-realtor check.

```mermaid
sequenceDiagram
    participant Spec as Specialist node
    participant Tools as app/tools.py
    participant Store as Store
    participant MCPClient as MCP client (stdio)
    participant MCP as app/mcp_server.py
    Spec->>Tools: applicable_rules (state, facts)
    Spec->>Tools: comparable_sales, price_range
    Spec->>Tools: screen_copy (fair-housing phrases)
    Tools->>Store: read rules and sales
    MCPClient->>MCP: disclosure.rules (state)
    MCP->>Tools: rules_for_state
    MCPClient->>MCP: comparables.search (state, beds)
    MCP->>Tools: comparable_sales
    Tools->>Store: read records
```
