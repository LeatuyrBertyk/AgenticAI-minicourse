"""Demo 4.3 - Expose the shop's order API as an MCP server with FastMCP.

Type hints become the input schema; the docstring is the description the model reads.

Run (stdio, normally started by a client):  python session4/s4_03_mcp_server.py
Inspect it:                                  npx @modelcontextprotocol/inspector python session4/s4_03_mcp_server.py
"""
from fastmcp import FastMCP

mcp = FastMCP("buoc-nhe-shop")
ORDERS = {"BN1024": {"status": "shipping", "eta": "2026-12-19"}}
TICKETS = []


@mcp.tool
def get_order_status(order_id: str) -> dict:
    """Get the delivery status of one order, e.g. BN1024. Read-only."""
    return ORDERS.get(order_id.upper(), {"error": "order not found"})


@mcp.tool
def create_exchange_ticket(order_id: str, new_size: str) -> dict:
    """Open a size-exchange ticket for an order. WRITES data: needs customer confirmation."""
    TICKETS.append({"order_id": order_id, "new_size": new_size})
    return {"ticket": f"EX-{len(TICKETS):03d}", "order_id": order_id, "new_size": new_size}


@mcp.resource("shop://policies/return")
def return_policy() -> str:
    return "Free size exchange within 7 days of delivery. Keep the tag and box."


if __name__ == "__main__":
    mcp.run(show_banner=False)   # stdio transport by default
