"""Demo 1.2 - Function calling: the model PROPOSES a call, the application EXECUTES it.

Run:  python session1/s1_02_function_calling.py [--real]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.llm import assistant_msg, chat, mode, tool_msg, tool_results, tool_schema  # noqa: E402

OWNERS = {"payment": "team-payments (on-call: Linh)", "auth": "team-identity"}


def get_component_owner(component: str) -> dict:
    return {"component": component, "owner": OWNERS.get(component, "unknown")}


TOOLS = [tool_schema("get_component_owner", "Return the team that owns a component.",
                     {"component": {"type": "string", "enum": ["payment", "auth", "search", "ui"]}})]


def fake(messages, tools):
    results = tool_results(messages)
    if not results:   # step 1: ask the application to run a tool
        return {"content": None,
                "tool_calls": [{"id": "call_1", "name": "get_component_owner", "args": {"component": "payment"}}]}
    return {"content": f"P0 payment issue. Route to {results[0]['owner']}.", "tool_calls": []}


def main():
    messages = [{"role": "user", "content": "Checkout returns HTTP 500 for every Visa card. "
                                            "Triage it and tell me which team should fix it."}]
    print("mode:", mode())
    reply = chat(messages, TOOLS, fake=fake)
    if not reply["tool_calls"]:
        print("model answered without the tool:", reply["content"])
        return
    call = reply["tool_calls"][0]
    print("1) model proposes :", call["name"], call["args"])

    if call["name"] not in {"get_component_owner"}:          # the application decides
        raise SystemExit("unknown tool, refuse")
    result = get_component_owner(**call["args"])
    print("2) app executes   :", result)

    messages += [assistant_msg(reply), tool_msg(call["id"], result)]
    final = chat(messages, TOOLS, fake=fake)
    print("3) model answers  :", final["content"])


if __name__ == "__main__":
    main()
