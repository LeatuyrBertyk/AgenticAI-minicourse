"""Demo 5.2 - Supervisor pattern: subagents as tools (LangChain) and as graph nodes (LangGraph).

Question from a customer: "How much is BN-RUN-02 and which size should I buy?"
The shop data is BIG (a long catalog page, many reviews). Who has to read it?

  A. agents as tools  : researcher and writer are create_agent agents, each wrapped in @tool;
                        the supervisor is another create_agent that calls those tools.
  B. graph supervisor : a StateGraph; the supervisor node picks the next worker with
                        Command(goto=...), every worker goes back to the supervisor.
  C. one agent        : the baseline, one create_agent with the raw data tools.

Watch the "biggest context" column: the supervisor never sees the raw data, the single
agent does. Watch "total tokens": splitting costs more on a small question.

Run:  python session5/s5_02_multi_agent.py               (A, B and C, offline)
      python session5/s5_02_multi_agent.py --only tools  (tools | graph | single)
      add --real to use the model from .env
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Literal, TypedDict

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.llm import MODEL, REAL, mode, tokens  # noqa: E402

from langchain.agents import create_agent  # noqa: E402
from langchain_core.language_models import BaseChatModel  # noqa: E402
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage  # noqa: E402
from langchain_core.outputs import ChatGeneration, ChatResult  # noqa: E402
from langchain_core.tools import tool  # noqa: E402
from langgraph.graph import START, StateGraph  # noqa: E402
from langgraph.types import Command  # noqa: E402

QUESTION = "How much is BN-RUN-02 and which size should I buy?"
CATALOG = "BN-RUN-02 running shoe, mesh upper, 1,290,000 VND, sizes 38-44, runs small. " * 30
REVIEWS = "Great grip on wet roads, but it runs small, size up. " * 40
CALLS = []                                     # (agent, input tokens) for every model call


# ---------------------------------------------------------------- raw data tools (big output)
@tool
def read_catalog(product: str) -> str:
    """Full catalog page of one product: price, sizes, fit. Long text."""
    return CATALOG


@tool
def read_reviews(product: str) -> str:
    """All customer reviews of one product. Long text."""
    return REVIEWS


# ---------------------------------------------------------------- offline fake model
def _n(msgs):
    return sum(isinstance(m, ToolMessage) for m in msgs)


def _tool(name, **args):
    return AIMessage("", tool_calls=[{"id": f"{name}{len(CALLS)}", "name": name, "args": args}])


def _last_tool(msgs):
    return [m for m in msgs if isinstance(m, ToolMessage)][-1].content


FAKE = {   # role -> fake answer; a real model gets the same prompts and tools
    "researcher": lambda m, t: [_tool("read_catalog", product="BN-RUN-02"),
                                _tool("read_reviews", product="BN-RUN-02")][_n(m)] if _n(m) < 2 else
                  "BN-RUN-02: 1,290,000 VND; reviews say it runs small -> size up.",
    "writer": lambda m, t: "Hi! BN-RUN-02 costs 1,290,000 VND. Customers say it runs small, so pick one size up.",
    "supervisor": lambda m, t: [_tool("ask_researcher", task=f"GOAL: price and fit. QUESTION: {QUESTION}"),
                                _tool("ask_writer", facts=_last_tool(m) if _n(m) else "")][_n(m)]
                  if _n(m) < 2 else _last_tool(m),
    "supervisor_node": lambda m, t: json.dumps({"next": "researcher" if "facts: (none)" in t else
                                       "writer" if "reply: (none)" in t else "FINISH"}),
    "single": lambda m, t: [_tool("read_catalog", product="BN-RUN-02"),
                            _tool("read_reviews", product="BN-RUN-02")][_n(m)] if _n(m) < 2 else
              "Hi! BN-RUN-02 costs 1,290,000 VND and runs small: pick one size up.",
}


def _size(messages):                           # what the model has to read on this call
    return sum(tokens(str(m.content)) + tokens(json.dumps(getattr(m, "tool_calls", []) or "")) for m in messages)


class FakeModel(BaseChatModel):
    @property
    def _llm_type(self):
        return "fake"

    def bind_tools(self, tools, **kw):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kw):
        role = messages[0].content.split(":")[0] if isinstance(messages[0], SystemMessage) else "?"
        CALLS.append((role, _size(messages)))
        user = next(m.content for m in messages if m.type == "human")
        msg = FAKE[role](messages, user)
        msg = msg if isinstance(msg, AIMessage) else AIMessage(msg)
        return ChatResult(generations=[ChatGeneration(message=msg)])


def make_model():
    if not REAL:
        return FakeModel()
    from langchain_openai import ChatOpenAI

    class Counted(ChatOpenAI):
        def _generate(self, messages, *a, **kw):
            CALLS.append((messages[0].content.split(":")[0], _size(messages)))
            return super()._generate(messages, *a, **kw)
    key = os.environ.get("OPENROUTER_API_KEY")
    return Counted(model=MODEL, temperature=0, api_key=key or os.environ.get("OPENAI_API_KEY"),
                   base_url=os.environ.get("OPENAI_BASE_URL", "https://openrouter.ai/api/v1") if key
                   else os.environ.get("OPENAI_BASE_URL"))


LLM = make_model()

# ---------------------------------------------------------------- the subagents (LangChain)
researcher = create_agent(LLM, tools=[read_catalog, read_reviews], system_prompt=(
    "researcher: Read the catalog and reviews with the tools. "
    "Return ONLY 1-2 lines of facts (price, fit). Never paste the raw text."))
writer = create_agent(LLM, system_prompt=(
    "writer: Write a short friendly reply to the customer from FACTS. Use only those facts."))


def last(agent, text):
    """Run an agent with a fresh context of its own; return only its final message."""
    return agent.invoke({"messages": [{"role": "user", "content": text}]})["messages"][-1].content


# ---------------------------------------------------------------- A. agents as tools
@tool
def ask_researcher(task: str) -> str:
    """Give a research task about a product (goal, question). Returns 1-2 lines of facts."""
    print(f"  [supervisor] calls ask_researcher(task={task[:40]!r}...)")
    out = last(researcher, task)
    print(f"    [researcher] -> {out}")
    return out


@tool
def ask_writer(facts: str) -> str:
    """Give verified facts; returns a reply ready to send to the customer."""
    print(f"  [supervisor] calls ask_writer(facts={facts[:40]!r}...)")
    out = last(writer, f"FACTS: {facts}\nQUESTION: {QUESTION}")
    print(f"    [writer    ] -> {out}")
    return out


supervisor = create_agent(LLM, tools=[ask_researcher, ask_writer], system_prompt=(
    "supervisor: You answer shop customers. Delegate: first ask_researcher, then ask_writer "
    "with the facts. Return the writer's reply as your final answer."))


def agents_as_tools():
    out = supervisor.invoke({"messages": [{"role": "user", "content": QUESTION}]})
    return out["messages"][-1].content


# ---------------------------------------------------------------- B. graph supervisor
class Ticket(TypedDict, total=False):
    question: str
    facts: str
    reply: str


ROUTER_PROMPT = ('supervisor_node: You are the supervisor. Workers: researcher (finds facts), writer (writes the '
                 'reply). Look at what is done and reply JSON {"next": "researcher" | "writer" | "FINISH"}.')
router = create_agent(LLM, system_prompt=ROUTER_PROMPT)


def supervisor_node(s: Ticket) -> Command[Literal["researcher", "writer", "__end__"]]:
    status = (f"question: {s['question']}\nfacts: {s.get('facts') or '(none)'}\n"
              f"reply: {'(done)' if s.get('reply') else '(none)'}")      # a short summary, not the raw data
    nxt = json.loads(re.search(r"\{.*\}", last(router, status), re.S).group(0))["next"]
    print(f"  [supervisor] next -> {nxt}")
    return Command(goto="__end__" if nxt == "FINISH" else nxt)


def researcher_node(s: Ticket) -> Command[Literal["supervisor"]]:
    facts = last(researcher, f"GOAL: price and fit. QUESTION: {s['question']}")
    print(f"    [researcher] -> {facts}")
    return Command(goto="supervisor", update={"facts": facts})


def writer_node(s: Ticket) -> Command[Literal["supervisor"]]:
    reply = last(writer, f"FACTS: {s['facts']}\nQUESTION: {s['question']}")
    print(f"    [writer    ] -> {reply}")
    return Command(goto="supervisor", update={"reply": reply})


def graph_supervisor():
    g = StateGraph(Ticket)
    g.add_node("supervisor", supervisor_node)
    g.add_node("researcher", researcher_node)
    g.add_node("writer", writer_node)
    g.add_edge(START, "supervisor")              # the other edges come from Command(goto=...)
    return g.compile().invoke({"question": QUESTION}, {"recursion_limit": 10})["reply"]


# ---------------------------------------------------------------- C. one agent (baseline)
single = create_agent(LLM, tools=[read_catalog, read_reviews], system_prompt=(
    "single: Answer the customer. Use the tools to check price and fit first."))


def one_agent():
    return single.invoke({"messages": [{"role": "user", "content": QUESTION}]})["messages"][-1].content


def report():
    by = {}
    for role, n in CALLS:
        by.setdefault(role, []).append(n)
    for role, ns in by.items():
        print(f"     {role:11} {len(ns)} calls, biggest context {max(ns):>5,} tokens")
    print(f"     total: {len(CALLS)} model calls, {sum(n for _, n in CALLS):,} input tokens\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["tools", "graph", "single"])
    a = ap.parse_args()
    print("mode:", mode(), "\nquestion:", QUESTION, "\n")
    runs = {"tools": ("A. agents as tools (LangChain)", agents_as_tools),
            "graph": ("B. graph supervisor (LangGraph)", graph_supervisor),
            "single": ("C. one agent with the raw tools", one_agent)}
    for key, (title, fn) in runs.items():
        if a.only and key != a.only:
            continue
        CALLS.clear()
        print(title)
        print(f"  => {fn()}")
        report()
