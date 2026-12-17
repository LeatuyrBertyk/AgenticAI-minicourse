"""Demo 1.3b - The same agent with LangChain's create_agent.

Same goal, same two tools as s1_03, but the loop is LangChain's:
  @tool          -> name, description and schema come from the function itself
  create_agent   -> replaces the hand-written for loop (model -> tools -> model ...)
  middleware     -> ModelCallLimitMiddleware is the step budget, declared instead of coded

Run:  python session1/s1_03b_create_agent.py              (offline fake model)
      python session1/s1_03b_create_agent.py --budget 2   (stops before it has an answer)
      python session1/s1_03b_create_agent.py --real       (real model from .env)
Needs: pip install langchain langchain-openai
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.llm import MODEL, REAL, mode  # noqa: E402  (also reads .env and --real)

from langchain.agents import create_agent  # noqa: E402
from langchain.agents.middleware import ModelCallLimitMiddleware  # noqa: E402
from langchain_core.language_models import BaseChatModel  # noqa: E402
from langchain_core.messages import AIMessage, ToolMessage  # noqa: E402
from langchain_core.outputs import ChatGeneration, ChatResult  # noqa: E402
from langchain_core.tools import tool  # noqa: E402

WEATHER = {"Nha Trang": ("sunny", 31), "Quy Nhon": ("rain", 26), "Mui Ne": ("sunny", 33)}


@tool
def search_travel_info(query: str) -> dict:
    """Find beach towns for a region. Use it to get town names."""
    return {"towns": ["Nha Trang", "Quy Nhon", "Mui Ne"]}


@tool
def weather_forecast(town: str) -> dict:
    """Weather for ONE town, e.g. town='Nha Trang'."""
    sky, temp = WEATHER.get(town, ("unknown", None))
    return {"town": town, "weather": sky, "temperature": temp}


class FakeModel(BaseChatModel):
    """Offline stand-in that follows the same rules as the fake in s1_03."""

    @property
    def _llm_type(self):
        return "fake"

    def bind_tools(self, tools, **kw):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kw):
        seen = [m for m in messages if isinstance(m, ToolMessage)]
        n = len(seen)
        if n == 0:
            msg = AIMessage("", tool_calls=[{"id": "c0", "name": "search_travel_info",
                                             "args": {"query": "beach South Central Vietnam"}}])
        elif n <= 3:
            town = ["Nha Trang", "Quy Nhon", "Mui Ne"][n - 1]
            msg = AIMessage("", tool_calls=[{"id": f"c{n}", "name": "weather_forecast", "args": {"town": town}}])
        else:
            msg = AIMessage("Sunny beach towns: Nha Trang, Mui Ne")
        return ChatResult(generations=[ChatGeneration(message=msg)])


def make_model():
    if not REAL:
        return FakeModel()
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=MODEL, temperature=0,
                      api_key=os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENAI_API_KEY"),
                      base_url=os.environ.get("OPENAI_BASE_URL", "https://openrouter.ai/api/v1")
                      if os.environ.get("OPENROUTER_API_KEY") else os.environ.get("OPENAI_BASE_URL"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=int, default=10, help="max model calls")
    budget = ap.parse_args().budget
    print("mode:", mode())

    agent = create_agent(
        model=make_model(),
        tools=[search_travel_info, weather_forecast],
        system_prompt="Use the tools to get facts, including town names. Answer in one sentence.",
        middleware=[ModelCallLimitMiddleware(run_limit=budget, exit_behavior="end")],   # step budget
    )
    result = agent.invoke({"messages": [{"role": "user",
                                         "content": "Suggest beach towns in South Central Vietnam with sunny weather."}]})

    step = 0
    for m in result["messages"]:                    # the agent state is just the list of messages
        if isinstance(m, AIMessage) and m.tool_calls:
            step += 1
            for c in m.tool_calls:
                print(f"  step {step}: {c['name']}({c['args']})")
        elif isinstance(m, ToolMessage):
            print(f"           -> {m.content}")
    last = result["messages"][-1]
    if "call limit" in str(last.content).lower():  # message added by ModelCallLimitMiddleware
        print(f"STOPPED: budget of {budget} model calls used up, no answer yet ({last.content})")
    else:
        print(f"DONE after {step + 1} model calls: {last.content}")
