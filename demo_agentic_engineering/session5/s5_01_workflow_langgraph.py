"""Demo 5.1 - A LangGraph workflow with branching, a checkpoint and a human approval gate.

classify -> faq | order | refund ; refund pauses with interrupt() until a human approves.
The checkpointer saves the state, so the run can resume later (even after a restart
if you swap InMemorySaver for SqliteSaver).

Run:  python session5/s5_01_workflow_langgraph.py [--real]   (--real: the LLM classifies)
"""
import sys
from pathlib import Path
from typing import Literal, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.llm import REAL, chat, mode  # noqa: E402


class Ticket(TypedDict, total=False):
    message: str
    route: str
    reply: str


ROUTES = ("faq", "order", "refund")


def classify(s: Ticket) -> Ticket:
    """The model only CHOOSES a label; the graph decides where each label goes."""
    if REAL:
        schema = {"type": "object", "properties": {"route": {"type": "string", "enum": list(ROUTES)}},
                  "required": ["route"], "additionalProperties": False}
        r = chat([{"role": "system", "content": "Classify the shoe-shop message: faq, order or refund. JSON."},
                  {"role": "user", "content": s["message"]}], json_schema=schema)
        import json
        route = json.loads(r["content"]).get("route")
        return {"route": route if route in ROUTES else "faq"}
    m = s["message"].lower()
    return {"route": "refund" if "refund" in m else "order" if "order" in m else "faq"}


def faq(s: Ticket) -> Ticket:
    return {"reply": "Free size exchange within 7 days."}


def order(s: Ticket) -> Ticket:
    return {"reply": "Order BN1024 is shipping, ETA 19/12."}


def refund(s: Ticket) -> Ticket:
    decision = interrupt({"ask": "Approve refund of 890,000 VND for BN1024?"})   # pause here
    return {"reply": "Refund approved and sent." if decision == "yes" else "Refund rejected by staff."}


g = StateGraph(Ticket)
for name, fn in [("classify", classify), ("faq", faq), ("order", order), ("refund", refund)]:
    g.add_node(name, fn)
g.add_edge(START, "classify")
g.add_conditional_edges("classify", lambda s: s["route"], ["faq", "order", "refund"])
for n in ("faq", "order", "refund"):
    g.add_edge(n, END)
app = g.compile(checkpointer=InMemorySaver())

if __name__ == "__main__":
    print("mode:", mode())
    for i, msg in enumerate(["What is your exchange policy?", "Where is my order?",
                             "I want a refund for BN1024"]):
        cfg = {"configurable": {"thread_id": f"t{i}"}}
        out = app.invoke({"message": msg}, cfg)
        if "__interrupt__" in out:                           # the graph is paused, state saved
            ask = out["__interrupt__"][0].value["ask"]
            print(f"{msg!r:32} -> PAUSED: {ask}")
            if sys.stdin.isatty():                                # a real person at the keyboard
                decision = input(f"{'':32}    approve? [yes/no] ").strip().lower()
            else:                                                 # run_all.sh / web page: no keyboard
                decision = "yes"
            out = app.invoke(Command(resume=decision), cfg)       # resume from the checkpoint
            print(f"{'':32}    resumed -> {out['reply']}")
        else:
            print(f"{msg!r:32} -> {out['route']:6} -> {out['reply']}")
