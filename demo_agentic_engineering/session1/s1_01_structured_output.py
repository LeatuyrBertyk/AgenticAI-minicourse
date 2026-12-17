"""Demo 1.1 - Structured output for an Issue Triage app.

Same issue, two ways of asking the model:
  1. prompt-only : "reply in JSON" -> the model may add prose, miss fields, invent values
  2. schema      : a Pydantic schema + validation + one retry with the error message

Run:  python session1/s1_01_structured_output.py          (offline fake model)
      python session1/s1_01_structured_output.py --real   (real model from .env)
"""
import json
import sys
from pathlib import Path
from typing import Literal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pydantic import BaseModel, Field, ValidationError  # noqa: E402

from common.llm import chat, mode  # noqa: E402

ISSUE = "Checkout button returns HTTP 500 for every Visa card since 14:30."


class IssueTriage(BaseModel):
    severity: Literal["P0", "P1", "P2", "P3"] = Field(description="P0 is the most severe")
    component: Literal["payment", "auth", "search", "ui"]
    summary: str = Field(max_length=80)


def fake(messages, tools):
    """Plays the model. First answer is 'chatty', the retry follows the schema."""
    retry = any("validation error" in (m["content"] or "") for m in messages)
    if retry:
        return {"content": '{"severity": "P0", "component": "payment", '
                           '"summary": "Visa payments fail with HTTP 500"}', "tool_calls": []}
    return {"content": 'Sure! Here is the triage:\n{"severity": "Critical", "component": "payment"}',
            "tool_calls": []}


def parse(text):
    start, end = text.find("{"), text.rfind("}")      # strip prose around the JSON
    return IssueTriage.model_validate(json.loads(text[start:end + 1]))


def check(raw):
    """Return (triage, None) if valid, else (None, short error text)."""
    try:
        return parse(raw), None
    except (ValidationError, ValueError) as e:
        if isinstance(e, ValidationError):
            return None, "; ".join(f"{x['loc'][0] if x['loc'] else 'json'}: {x['msg']}" for x in e.errors())
        return None, f"not JSON: {e}"


def main():
    print("mode:", mode())
    messages = [{"role": "system", "content": "Triage the issue. Reply in JSON."},
                {"role": "user", "content": ISSUE}]
    print("1) prompt-only")
    raw = chat(messages, fake=fake)["content"] or ""
    print("   model said:", raw.replace("\n", " ")[:200])
    triage, errors = check(raw)
    if triage:
        # Real models often get lucky here. Nothing guaranteed the field names or the enum values.
        print("   valid by luck (no schema was given) ->", triage.model_dump())
        print("\n2) schema + validation (same request, now constrained)")
    else:
        print("   INVALID ->", errors)
        print("\n2) schema + validation + retry")
        messages += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": f"validation error: {errors}. Return only JSON."}]
    for attempt in range(1, 3):                       # at most 2 tries, then give up loudly
        raw = chat(messages, fake=fake, json_schema=IssueTriage.model_json_schema())["content"] or ""
        triage, errors = check(raw)
        if triage:
            break
        print(f"   attempt {attempt} INVALID ->", errors)
        messages += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": f"validation error: {errors}. Return only JSON."}]
    if not triage:
        raise SystemExit("still invalid after 2 tries: hand the issue to a human")
    print("   VALID   ->", triage.model_dump())
    print("   code can now branch on it:", "page on-call!" if triage.severity == "P0" else "queue it")


if __name__ == "__main__":
    main()
