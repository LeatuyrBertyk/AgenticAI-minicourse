"""Demo 2.4 - A tool contract: name, description, typed schema, side effect, useful errors.

The model only sees the contract, never your code. Errors must say what to do next,
so the model can fix its own call instead of guessing.

Run:  python session2/s2_04_tool_contract.py [--real]
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.llm import assistant_msg, chat, mode, tool_msg, tool_results, tool_schema  # noqa: E402

BAD = tool_schema("order", "Order tool.", {"x": {"type": "string"}})
GOOD = tool_schema(
    "shop_get_order_status",
    "Get the delivery status of ONE order. Use when the customer gives an order id. "
    "Do NOT use for returns (use shop_create_exchange_ticket). "
    "order_id looks like 'BN1024'. Returns status and ETA. Read-only.",
    {"order_id": {"type": "string", "pattern": "^BN[0-9]{4}$"}})
ORDERS = {"BN1024": {"status": "shipping", "eta": "2026-12-19"}}


def shop_get_order_status(order_id: str = "") -> dict:
    if not re.fullmatch(r"BN\d{4}", order_id or ""):
        return {"ok": False, "error": "invalid order_id", "hint": "use the format BN + 4 digits, e.g. BN1024"}
    if order_id not in ORDERS:
        return {"ok": False, "error": "order not found", "hint": "ask the customer to check the id"}
    return {"ok": True, "order_id": order_id, **ORDERS[order_id]}


def fake(messages, tools):
    res = tool_results(messages)
    if not res:   # the customer wrote "order 1024", the model passes it as-is
        return {"content": None, "tool_calls": [{"id": "c1", "name": "shop_get_order_status",
                                                 "args": {"order_id": "1024"}}]}
    if not res[-1]["ok"] and "BN" in res[-1]["hint"]:   # the hint tells it how to fix the call
        return {"content": None, "tool_calls": [{"id": "c2", "name": "shop_get_order_status",
                                                 "args": {"order_id": "BN1024"}}]}
    return {"content": f"Your order is {res[-1]['status']}, ETA {res[-1]['eta']}.", "tool_calls": []}


if __name__ == "__main__":
    print("mode:", mode())
    print("BAD contract :", BAD["function"])
    print("GOOD contract:", GOOD["function"]["name"], "-", GOOD["function"]["description"][:70], "...\n")
    messages = [{"role": "user", "content": "Where is my order 1024?"}]
    for _ in range(4):
        reply = chat(messages, [GOOD], fake=fake)
        messages.append(assistant_msg(reply))
        if not reply["tool_calls"]:
            print("final:", reply["content"])
            break
        call = reply["tool_calls"][0]
        result = shop_get_order_status(**call["args"])
        print(f"call {call['args']} -> {result}")
        messages.append(tool_msg(call["id"], result))
