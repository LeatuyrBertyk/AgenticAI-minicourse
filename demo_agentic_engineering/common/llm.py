"""Tiny LLM wrapper used by every demo.

Default: OFFLINE. Each demo passes a `fake` function that plays the model with fixed rules,
so the demo runs the same way every time, with no API key and no network.

Real model (optional): add `--real` to any demo command (or set DEMO_REAL=1).
Keys are read from demos/.env (see .env.example):
    OPENROUTER_API_KEY=sk-or-...     # or OPENAI_API_KEY=... for OpenAI directly
    DEMO_MODEL=openai/gpt-4o-mini    # any tool-calling model on OpenRouter
Requires `pip install openai`.

Every call returns the same shape:
    {"content": str | None, "tool_calls": [{"id": str, "name": str, "args": dict}]}
"""
import json
import os
import sys
from pathlib import Path


def _load_env(path=Path(__file__).resolve().parents[1] / ".env"):
    """Tiny .env reader (KEY=VALUE per line), so the demos need no extra package."""
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


_load_env()
if "--real" in sys.argv:                 # `python demo.py --real` = DEMO_REAL=1
    sys.argv.remove("--real")
    os.environ["DEMO_REAL"] = "1"
REAL = os.environ.get("DEMO_REAL") == "1"
MODEL = os.environ.get("DEMO_MODEL", "openai/gpt-4o-mini")


def _client():
    from openai import OpenAI
    key = os.environ.get("OPENROUTER_API_KEY")
    if key:
        return OpenAI(api_key=key, base_url=os.environ.get("OPENAI_BASE_URL", "https://openrouter.ai/api/v1"))
    return OpenAI(base_url=os.environ.get("OPENAI_BASE_URL"))      # OPENAI_API_KEY from env


def mode():
    return f"REAL model: {MODEL}" if REAL else "OFFLINE fake model"


def tool_schema(name, description, properties, required=None):
    """Build an OpenAI-style tool definition."""
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties,
                       "required": required or list(properties)}}}


def chat(messages, tools=None, fake=None, json_schema=None):
    """Send messages to the model (fake by default) and return a normalized reply."""
    if not REAL:
        return fake(messages, tools)
    kw = {"model": MODEL, "messages": messages, "temperature": 0}
    if tools:
        kw["tools"] = tools
    if json_schema:
        kw["response_format"] = {"type": "json_schema",
                                 "json_schema": {"name": "out", "schema": json_schema}}
    msg = _client().chat.completions.create(**kw).choices[0].message
    calls = [{"id": c.id, "name": c.function.name, "args": json.loads(c.function.arguments or "{}")}
             for c in (msg.tool_calls or [])]
    return {"content": msg.content, "tool_calls": calls}


def assistant_msg(reply):
    """Convert a reply back into a message we can append to the history."""
    m = {"role": "assistant", "content": reply["content"]}
    if reply["tool_calls"]:
        m["tool_calls"] = [{"id": c["id"], "type": "function",
                            "function": {"name": c["name"], "arguments": json.dumps(c["args"])}}
                           for c in reply["tool_calls"]]
    return m


def tool_msg(call_id, result):
    return {"role": "tool", "tool_call_id": call_id, "content": json.dumps(result)}


def last_user(messages):
    return next(m["content"] for m in reversed(messages) if m["role"] == "user")


def tool_results(messages):
    """All tool results seen so far, as parsed JSON."""
    return [json.loads(m["content"]) for m in messages if m["role"] == "tool"]


def tokens(text):
    """Rough token count: about 4 characters per token for English."""
    return max(1, len(text) // 4)
