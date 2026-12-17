"""Demo 1.3 - A hand-written agent loop with two tools and a step budget.

Goal: "Suggest beach towns in South Central Vietnam with sunny weather."
The loop is: build context -> model picks an action -> harness runs the tool
-> append observation -> check stop conditions.

Run:  python session1/s1_03_agent_loop.py              (budget = 10 steps)
      python session1/s1_03_agent_loop.py --budget 2   (stops before it has an answer)
      python session1/s1_03_agent_loop.py --real       (real model from .env)
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.llm import assistant_msg, chat, mode, tool_msg, tool_results, tool_schema  # noqa: E402

TOWNS = ["Nha Trang", "Quy Nhon", "Mui Ne"]
WEATHER = {"Nha Trang": ("sunny", 31), "Quy Nhon": ("rain", 26), "Mui Ne": ("sunny", 33)}


def search_travel_info(query: str = "") -> dict:
    return {"towns": TOWNS}


def weather_forecast(town: str = "") -> dict:
    sky, temp = WEATHER.get(town, ("unknown", None))
    return {"town": town, "weather": sky, "temperature": temp}   # small, structured observation


TOOLS = {"search_travel_info": search_travel_info, "weather_forecast": weather_forecast}
SCHEMAS = [tool_schema("search_travel_info", "Find beach towns for a region. Use it to get town names.",
                       {"query": {"type": "string"}}),
           tool_schema("weather_forecast", "Weather for ONE town, e.g. town='Nha Trang'.",
                       {"town": {"type": "string"}})]
SYSTEM = "Use the tools to get facts, including town names. Answer in one sentence."


def fake(messages, tools):
    seen = tool_results(messages)
    if not seen:
        return {"content": None, "tool_calls": [{"id": "c0", "name": "search_travel_info",
                                                 "args": {"query": "beach South Central Vietnam"}}]}
    checked = [r["town"] for r in seen if "town" in r]
    todo = [t for t in seen[0]["towns"] if t not in checked]
    if todo:
        return {"content": None, "tool_calls": [{"id": f"c{len(seen)}", "name": "weather_forecast",
                                                 "args": {"town": todo[0]}}]}
    sunny = [r["town"] for r in seen[1:] if r["weather"] == "sunny"]
    return {"content": "Sunny beach towns: " + ", ".join(sunny), "tool_calls": []}


def run(goal, budget):
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": goal}]
    for step in range(1, budget + 1):                      # budget = stop condition #2
        reply = chat(messages, SCHEMAS, fake=fake)         # model chooses the next action
        messages.append(assistant_msg(reply))
        if not reply["tool_calls"]:                        # stop condition #1: final answer
            return f"DONE after {step} steps: {reply['content']}"
        for call in reply["tool_calls"]:                   # harness runs the tools
            fn = TOOLS.get(call["name"])
            result = fn(**call["args"]) if fn else {"error": f"unknown tool {call['name']}"}
            print(f"  step {step}: {call['name']}({call['args']}) -> {result}")
            messages.append(tool_msg(call["id"], result))
    return f"STOPPED: budget of {budget} steps used up, no answer yet (report it, do not pretend)"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=int, default=10)
    print("mode:", mode())
    print(run("Suggest beach towns in South Central Vietnam with sunny weather.", ap.parse_args().budget))
