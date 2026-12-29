"""MCP server exposing the listing tools (Model Context Protocol, official Python SDK / FastMCP).

Run over stdio for an MCP client:  python -m app.mcp_server
Read-only: drafting and approval stay on the REST API, where the realtor's identity is checked.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from app import tools as listing_tools
from app.config import get_settings
from app.store import Store, build_store

mcp = FastMCP("property-listing")
_store: Store | None = None


def bind_store(store: Store) -> None:
    global _store
    _store = store


def _s() -> Store:
    global _store
    if _store is None:
        bind_store(build_store(get_settings().database_url))
    assert _store is not None
    return _store


@mcp.tool(name="disclosure.rules")
def disclosure_rules(state: str) -> list[dict[str, Any]]:
    """Disclosure rules for a state, with the source of each rule."""
    return listing_tools.rules_for_state(_s(), state)


@mcp.tool(name="comparables.search")
def comparables_search(state: str, beds: int) -> list[dict[str, Any]]:
    """Comparable sales in the state with a similar number of bedrooms."""
    return listing_tools.comparable_sales(_s(), state, beds)


if __name__ == "__main__":
    mcp.run()
