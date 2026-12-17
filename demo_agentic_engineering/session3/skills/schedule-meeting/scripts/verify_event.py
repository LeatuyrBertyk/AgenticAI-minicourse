"""Deterministic check used by the skill: exactly one event for this idempotency key."""
import json
import sys
from pathlib import Path

events = json.loads(Path(sys.argv[2] if len(sys.argv) > 2 else "calendar.json").read_text())
n = sum(e["key"] == sys.argv[1] for e in events)
print("OK" if n == 1 else f"FAIL: {n} events")
