"""Demo 5.4 - Five ways to organise agents, built with LangChain + LangGraph.

Same shop task in every pattern: write a short Facebook post about the Runner X shoe.
  LangChain  create_agent : each agent (its own prompt, its own tools)
  LangGraph  StateGraph   : who talks to whom, in which order, and when to stop

  1. sequential  : research -> write -> check                 (add_edge in a line)
  2. manager     : workers run in parallel, results merged     (Send + reducer)
  3. debate      : writer <-> reviewer, code keeps max_rounds  (conditional edge loop)
  4. group chat  : everyone reads one shared transcript        (round-robin speaker)
  5. human       : pause before publishing, resume later       (interrupt + checkpointer)

Run:  python session5/s5_04_multi_agent_patterns.py                          (all five, offline)
      python session5/s5_04_multi_agent_patterns.py --only debate --picky --max-rounds 4
      python session5/s5_04_multi_agent_patterns.py --only human --decision reject
      add --real to use the model from .env
"""
import argparse
import json
import operator
import os
import re
import sys
from pathlib import Path
from typing import Annotated, TypedDict

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.llm import MODEL, REAL, mode  # noqa: E402

from langchain.agents import create_agent  # noqa: E402
from langchain_core.language_models import BaseChatModel  # noqa: E402
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage  # noqa: E402
from langchain_core.outputs import ChatGeneration, ChatResult  # noqa: E402
from langchain_core.tools import tool  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from langgraph.graph import END, START, StateGraph  # noqa: E402
from langgraph.types import Command, Send, interrupt  # noqa: E402

PRODUCTS = {"Runner X": {"price": 890_000, "sizes": [39, 41, 42]}}
REVIEWS = {"Runner X": ["light and soft", "runs a bit small"]}
CALLS = []          # one entry per model call: the cost of each pattern
PICKY = False       # --picky: the reviewer never approves


# ---------------------------------------------------------------- tools (plain functions)
@tool
def get_product(name: str) -> dict:
    """Price and sizes in stock for one product, e.g. name='Runner X'."""
    return {"product": name, **PRODUCTS[name]}


@tool
def get_reviews(name: str) -> dict:
    """Short customer review notes for one product."""
    return {"product": name, "notes": REVIEWS[name]}


# ---------------------------------------------------------------- offline fake model
def _seen(msgs):                                   # every tool result so far, merged
    out = {}
    for m in msgs:
        if isinstance(m, ToolMessage):
            out.update(json.loads(m.content))
    return out


def _n(msgs):                                      # how many tool results so far
    return sum(isinstance(m, ToolMessage) for m in msgs)


def _call(name):
    return AIMessage("", tool_calls=[{"id": name, "name": name, "args": {"name": "Runner X"}}])


def _post(facts, feedback):
    text = f"{facts['product']}: {facts['price']:,} VND, feels {facts['notes'][0]}."
    return text + (" Tip: it runs small, pick one size up." if feedback else "")


FAKE = {   # role -> what the fake model answers; a real model gets the same prompts
    "researcher": lambda m, t: _call(["get_product", "get_reviews"][_n(m)]) if _n(m) < 2 else
                  json.dumps(_seen(m)),
    "stock_worker": lambda m, t: _call("get_product") if not _seen(m) else
                  json.dumps({"source": "stock", **_seen(m)}),
    "review_worker": lambda m, t: _call("get_reviews") if not _seen(m) else
                  json.dumps({"source": "reviews", **_seen(m)}),
    "writer": lambda m, t: _post(js(t), "FEEDBACK:" in t),
    "checker": lambda m, t: "OK" if f"{js(t)['price']:,}" in t.split("POST:")[1] else "WRONG PRICE",
    "reviewer": lambda m, t: json.dumps({"approved": False, "comment": "mention that it runs small"}
                                        if PICKY or "size up" not in t else {"approved": True, "comment": "good"}),
    "marketer": lambda m, t: "Draft: Runner X, light and soft, only 890,000 VND!",
    "stock_keeper": lambda m, t: "Sizes 39, 41, 42 in stock. It runs small, tell buyers to size up.",
    "editor": lambda m, t: ("FINAL: Runner X, 890,000 VND, light and soft. Runs small, pick one size up. DONE"
                            if "size up" in t else "Need stock info first."),
}


class FakeModel(BaseChatModel):
    @property
    def _llm_type(self):
        return "fake"

    def bind_tools(self, tools, **kw):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kw):
        role = messages[0].content.split(":")[0] if isinstance(messages[0], SystemMessage) else "?"
        CALLS.append(role)
        user = next(m.content for m in messages if m.type == "human")
        msg = FAKE[role](messages, user)
        msg = msg if isinstance(msg, AIMessage) else AIMessage(msg)
        return ChatResult(generations=[ChatGeneration(message=msg)])


def make_model():
    if not REAL:
        return FakeModel()
    from langchain_openai import ChatOpenAI

    class Counted(ChatOpenAI):                     # count real calls the same way
        def _generate(self, messages, *a, **kw):
            CALLS.append("llm")
            return super()._generate(messages, *a, **kw)
    key = os.environ.get("OPENROUTER_API_KEY")
    return Counted(model=MODEL, temperature=0, api_key=key or os.environ.get("OPENAI_API_KEY"),
                   base_url=os.environ.get("OPENAI_BASE_URL", "https://openrouter.ai/api/v1") if key
                   else os.environ.get("OPENAI_BASE_URL"))


def js(text):                                      # first {...} in a reply -> dict
    return json.loads(re.search(r"\{.*\}", text, re.S).group(0))


# ---------------------------------------------------------------- the agents (LangChain)
MODEL_ = make_model()
JSON = "Reply with ONE JSON object only."


def agent(role, prompt, tools=()):
    return create_agent(MODEL_, tools=list(tools), system_prompt=f"{role}: {prompt}")


AG = {
    "researcher": agent("researcher", f"Collect price, sizes and review notes with the tools. {JSON}",
                        [get_product, get_reviews]),
    "stock_worker": agent("stock_worker", f'Get price and sizes. {JSON} Include "source": "stock".',
                          [get_product]),
    "review_worker": agent("review_worker", f'Get review notes. {JSON} Include "source": "reviews".',
                           [get_reviews]),
    "writer": agent("writer", "Write a one-line Facebook post from FACTS. Apply FEEDBACK if given."),
    "checker": agent("checker", "Answer OK if the price in POST matches FACTS, else WRONG PRICE."),
    "reviewer": agent("reviewer", f'Review POST. It must tell buyers the shoe runs small. {JSON} '
                                  'Keys: approved (bool), comment.'),
    "marketer": agent("marketer", "Group chat. Propose or improve the post in one sentence."),
    "stock_keeper": agent("stock_keeper", "Group chat. Add stock and sizing facts in one sentence."),
    "editor": agent("editor", "Group chat. When the post is complete write 'FINAL: <post> DONE'."),
}


def ask(role, *parts):
    """Call one agent with a fresh context; return its last message."""
    out = AG[role].invoke({"messages": [{"role": "user", "content": "\n".join(parts)}]})
    text = out["messages"][-1].content
    print(f"  [{role:13}] {text[:105]}")
    return text


def line(g, *nodes):                               # START -> a -> b -> ... -> END
    for a, b in zip((START,) + nodes, nodes + (END,)):
        g.add_edge(a, b)


# ---------------------------------------------------------------- 1. sequential
class Post(TypedDict, total=False):
    facts: str
    post: str
    check: str


def sequential():
    g = StateGraph(Post)
    g.add_node("research", lambda s: {"facts": ask("researcher", "Product: Runner X")})
    g.add_node("write", lambda s: {"post": ask("writer", f"FACTS: {s['facts']}")})
    g.add_node("check", lambda s: {"check": ask("checker", f"FACTS: {s['facts']}", f"POST: {s['post']}")})
    line(g, "research", "write", "check")
    s = g.compile().invoke({})
    return f"{s['post']} (check: {s['check']})"


# ---------------------------------------------------------------- 2. manager + workers
class Team(TypedDict, total=False):
    results: Annotated[list, operator.add]         # parallel workers append, never overwrite
    post: str


def manager():
    g = StateGraph(Team)
    g.add_node("worker", lambda s: {"results": [js(ask(s["role"], "Product: Runner X"))]})
    g.add_node("write", lambda s: {"post": ask("writer", "FACTS: " + json.dumps(
        {k: v for r in s["results"] for k, v in r.items() if k != "source"}))})   # merge STRUCTURED data
    g.add_conditional_edges(START, lambda s: [Send("worker", {"role": r})          # the manager splits
                                              for r in ("stock_worker", "review_worker")], ["worker"])
    g.add_edge("worker", "write")
    g.add_edge("write", END)
    return g.compile().invoke({})["post"]


# ---------------------------------------------------------------- 3. debate / peer review
class Review(TypedDict, total=False):
    facts: str
    post: str
    feedback: str
    approved: bool
    rounds: int


def debate(max_rounds):
    def write(s):
        fb = f"FEEDBACK: {s['feedback']}" if s.get("feedback") else ""
        return {"post": ask("writer", f"FACTS: {s['facts']}", fb), "rounds": s.get("rounds", 0) + 1}

    def review(s):
        v = js(ask("reviewer", f"POST: {s['post']}"))
        return {"approved": v["approved"], "feedback": v["comment"]}

    def after_review(s):                           # code, not the agents, owns the round limit
        if s["approved"]:
            return "done"
        return "human" if s["rounds"] >= max_rounds else "again"

    g = StateGraph(Review)
    g.add_node("research", lambda s: {"facts": ask("researcher", "Product: Runner X")})
    g.add_node("write", write)
    g.add_node("review", review)
    g.add_edge(START, "research")
    g.add_edge("research", "write")
    g.add_edge("write", "review")
    g.add_conditional_edges("review", after_review, {"done": END, "human": END, "again": "write"})
    s = g.compile().invoke({}, {"recursion_limit": 4 * max_rounds + 5})
    if s["approved"]:
        return f"approved in round {s['rounds']}: {s['post']}"
    return f"STOPPED after {s['rounds']} rounds without approval -> send to a human"


# ---------------------------------------------------------------- 4. group chat
SPEAKERS = ["marketer", "stock_keeper", "editor"]


class Chat(TypedDict, total=False):
    transcript: Annotated[list, operator.add]      # the shared room: everyone reads all of it
    turn: int


def group_chat(max_turns=6):
    def speak(role):
        def node(s):
            said = ask(role, "TRANSCRIPT:", *s.get("transcript", []))
            return {"transcript": [f"{role}: {said}"], "turn": s.get("turn", 0) + 1}
        return node

    def next_speaker(s):
        if s["transcript"][-1].endswith("DONE") or s["turn"] >= max_turns:
            return END
        return SPEAKERS[s["turn"] % len(SPEAKERS)]  # round-robin; a model could pick instead

    g = StateGraph(Chat)
    for r in SPEAKERS:
        g.add_node(r, speak(r))
        g.add_conditional_edges(r, next_speaker, SPEAKERS + [END])
    g.add_edge(START, SPEAKERS[0])
    s = g.compile().invoke({})
    return s["transcript"][-1]


# ---------------------------------------------------------------- 5. human in the loop
class Approval(TypedDict, total=False):
    facts: str
    post: str
    decision: str
    published: bool


def human(decision):
    def approve(s):
        return {"decision": interrupt({"post": s["post"]})}     # pause; nothing published yet

    def publish(s):                                # the real action comes AFTER the approval
        return {"published": s["decision"] == "approve"}

    g = StateGraph(Approval)
    g.add_node("research", lambda s: {"facts": ask("researcher", "Product: Runner X")})
    g.add_node("write", lambda s: {"post": ask("writer", f"FACTS: {s['facts']}")})
    g.add_node("approve", approve)
    g.add_node("publish", publish)
    line(g, "research", "write", "approve", "publish")
    app = g.compile(checkpointer=InMemorySaver())
    cfg = {"configurable": {"thread_id": "post-runner-x"}}
    out = app.invoke({}, cfg)
    print(f"  PAUSED at {app.get_state(cfg).next}, waiting for a human ...")
    out = app.invoke(Command(resume=decision), cfg)              # later: the owner clicks a button
    print(f"  resumed with {decision!r}")
    return "published" if out["published"] else "not published (rejected by a human)"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["sequential", "manager", "debate", "group", "human"])
    ap.add_argument("--max-rounds", type=int, default=3)
    ap.add_argument("--picky", action="store_true", help="the reviewer never approves")
    ap.add_argument("--decision", default="approve", choices=["approve", "reject"])
    a = ap.parse_args()
    PICKY = a.picky
    print("mode:", mode(), "\n")
    runs = {"sequential": ("1. sequential", sequential), "manager": ("2. manager + workers", manager),
            "debate": ("3. debate / peer review", lambda: debate(a.max_rounds)),
            "group": ("4. group chat", group_chat), "human": ("5. human in the loop", lambda: human(a.decision))}
    for key, (title, fn) in runs.items():
        if a.only and key != a.only:
            continue
        CALLS.clear()
        print(title)
        result = fn()
        print(f"  => {result}\n     model calls: {len(CALLS)}\n")
