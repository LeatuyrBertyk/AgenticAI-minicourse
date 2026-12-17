"""Demo 1.4 - Stop conditions the harness checks (not the model).

A broken tool keeps failing and the model keeps retrying the same call.
Without a loop detector the agent burns the whole budget; with it, the harness
stops early and hands the task to a human.

Run:  python session1/s1_04_stop_conditions.py [--real]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.llm import assistant_msg, chat, mode, tool_msg, tool_schema  # noqa: E402

TOOLS = [tool_schema("track_order", "Track one order by id, e.g. BN1024.", {"order_id": {"type": "string"}})]


def track_order(order_id: str) -> dict:
    return {"error": "shipping API timeout"}           # always fails


def fake(messages, tools):                              # the model never gives up
    return {"content": None, "tool_calls": [{"id": f"c{len(messages)}", "name": "track_order",
                                             "args": {"order_id": "BN1024"}}]}


def run(max_steps=8, max_repeats=None):
    messages, seen = [{"role": "user", "content": "Where is order BN1024?"}], {}
    for step in range(1, max_steps + 1):
        reply = chat(messages, TOOLS, fake=fake)
        messages.append(assistant_msg(reply))
        if not reply["tool_calls"]:
            return f"model stopped by itself: {reply['content'][:80]!r}", step
        for call in reply["tool_calls"]:
            key = call["name"] + json.dumps(call["args"], sort_keys=True)
            seen[key] = seen.get(key, 0) + 1
            if max_repeats and seen[key] > max_repeats:          # loop detector
                return f"loop detected ({call['name']} x{seen[key]}) -> hand off to a human", step
            messages.append(tool_msg(call["id"], track_order(**call["args"])))
    return "budget exhausted", max_steps


if __name__ == "__main__":
    print("mode:", mode())
    print("without loop detector:", run())
    print("with loop detector   :", run(max_repeats=2))
