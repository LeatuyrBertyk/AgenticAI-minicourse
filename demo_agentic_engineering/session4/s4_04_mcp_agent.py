"""Demo 4.4 - An agent that discovers and calls tools from an MCP server.

The agent code does not import the shop code: it starts the server, lists its tools
over MCP, turns them into tool schemas for the model, then routes tool calls back.

Run:  python session4/s4_04_mcp_agent.py [--real]
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastmcp import Client  # noqa: E402

from common.llm import assistant_msg, chat, mode, tool_msg, tool_results  # noqa: E402

SERVER = str(Path(__file__).with_name("s4_03_mcp_server.py"))


def fake(messages, tools):
    if not tool_results(messages):
        return {"content": None, "tool_calls": [{"id": "c1", "name": "get_order_status",
                                                 "args": {"order_id": "BN1024"}}]}
    r = tool_results(messages)[-1]
    return {"content": f"Order BN1024 is {r['status']}, ETA {r['eta']}.", "tool_calls": []}


async def main():
    print("mode:", mode())
    async with Client(SERVER) as client:                       # stdio: client starts the server
        tools = await client.list_tools()
        print("tools from MCP server:", [t.name for t in tools])
        schemas = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                     "parameters": getattr(t, "input_schema", None) or t.inputSchema}} for t in tools]
        policy = await client.read_resource("shop://policies/return")
        print("resource:", policy[0].text)

        messages = [{"role": "user", "content": "Where is my order BN1024?"}]
        for _ in range(3):
            reply = chat(messages, schemas, fake=fake)
            messages.append(assistant_msg(reply))
            if not reply["tool_calls"]:
                print("final:", reply["content"])
                break
            for call in reply["tool_calls"]:
                res = await client.call_tool(call["name"], call["args"])
                print(f"MCP call {call['name']}({call['args']}) -> {res.data}")
                messages.append(tool_msg(call["id"], res.data))


if __name__ == "__main__":
    asyncio.run(main())
