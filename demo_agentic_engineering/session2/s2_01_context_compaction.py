"""Demo 2.1 - Context grows every turn; compaction keeps it under budget.

A support agent runs 30 turns. Each turn adds a user message, a tool result and a reply.
  - no compaction : the whole history is re-sent every turn -> input tokens grow fast
  - compaction    : when history > BUDGET tokens, old turns become one structured checkpoint

Run:  python session2/s2_01_context_compaction.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.llm import tokens  # noqa: E402

BUDGET, KEEP_LAST = 2_000, 4
SYSTEM = "You are the support agent of Buoc Nhe shoe shop. " * 10


def turn(i):
    return [{"role": "user", "content": f"Turn {i}: customer asks about order BN{1000 + i}."},
            {"role": "tool", "content": json.dumps({"order": f"BN{1000 + i}", "status": "shipping",
                                                    "log": "scan event " * 40})},   # bulky tool output
            {"role": "assistant", "content": f"Order BN{1000 + i} is shipping."}]


def size(msgs):
    return sum(tokens(m["content"]) for m in msgs)


def compact(history):
    """Replace old turns with a short checkpoint: facts and open items, not raw logs."""
    old, recent = history[:-KEEP_LAST * 3], history[-KEEP_LAST * 3:]
    orders = sorted({json.loads(m["content"])["order"] for m in old if m["role"] == "tool"})
    checkpoint = {"role": "system", "content": json.dumps(
        {"checkpoint": True, "orders_discussed": orders, "open_items": [], "customer_mood": "calm"})}
    return [checkpoint] + recent


def simulate(use_compaction):
    history, total_in = [], 0
    for i in range(1, 31):
        history += turn(i)
        if use_compaction and size(history) > BUDGET:
            history = compact(history)
        total_in += tokens(SYSTEM) + size(history)          # what we pay to send each turn
    return size(history), total_in


if __name__ == "__main__":
    for flag in (False, True):
        last, total = simulate(flag)
        print(f"compaction={flag!s:5}  context at turn 30: {last:6,} tokens   "
              f"input tokens over 30 turns: {total:8,}")
