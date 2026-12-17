"""Demo 2.2 - Long-term memory with a lifecycle: write, update, recall, forget.

Memory lives OUTSIDE the model (a JSON file). Each fact keeps its source and date,
so a newer fact can replace an older one instead of piling up contradictions.

Run:  python session2/s2_02_memory.py
"""
import json
from datetime import date
from pathlib import Path

STORE = Path(__file__).with_name("memory.json")


class Memory:
    def __init__(self, path=STORE):
        self.path = path
        self.facts = json.loads(path.read_text() or "{}") if path.exists() else {}

    def remember(self, key, value, source):
        old = self.facts.get(key)
        self.facts[key] = {"value": value, "source": source, "date": str(date.today())}
        self._save()
        return f"updated (was: {old['value']})" if old else "added"

    def forget(self, key):
        self.facts.pop(key, None)
        self._save()

    def recall(self, keys=None):
        """Only the facts the current task needs go into the context."""
        items = self.facts if keys is None else {k: self.facts[k] for k in keys if k in self.facts}
        return "\n".join(f"- {k}: {v['value']} (source: {v['source']}, saved {v['date']})" for k, v in items.items())

    def _save(self):
        self.path.write_text(json.dumps(self.facts, indent=2))


if __name__ == "__main__":
    STORE.write_text("{}")                     # start the demo from an empty memory
    print("session 1")
    m = Memory()
    print("  shoe_size ->", m.remember("shoe_size", "EU 39", "chat 2026-12-01"))
    print("  style     ->", m.remember("style", "running shoes", "chat 2026-12-01"))
    print("  temp_mood ->", m.remember("temp_mood", "annoyed about late delivery", "chat 2026-12-01"))

    print("session 2 (new process, same file)")
    m = Memory()
    print("  shoe_size ->", m.remember("shoe_size", "EU 40", "chat 2026-12-08"))  # conflict: newer wins
    m.forget("temp_mood")                                                       # short-lived, do not keep
    print("  context for 'recommend shoes':\n" + m.recall(["shoe_size", "style"]))
