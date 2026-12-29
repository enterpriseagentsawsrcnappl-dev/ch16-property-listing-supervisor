import asyncio

from app import mcp_server
from app.seed import seed
from app.store import MemoryStore


def test_mcp_server_exposes_two_read_only_tools():
    names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert names == {"disclosure.rules", "comparables.search"}


def test_mcp_tools_use_the_bound_store():
    store = MemoryStore()
    seed(store)
    mcp_server.bind_store(store)
    rules = str(asyncio.run(mcp_server.mcp.call_tool("disclosure.rules", {"state": "DS"})))
    assert "DS-LEAD-01" in rules
    comps = str(asyncio.run(mcp_server.mcp.call_tool("comparables.search", {"state": "DT", "beds": 3})))
    assert "CMP-DT" in comps
