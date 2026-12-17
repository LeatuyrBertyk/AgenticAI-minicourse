"""Demo 3.1 - Agent Skills with progressive disclosure.

Level 1: only name + description of EVERY skill sit in the system prompt (cheap).
Level 2: the full SKILL.md body is loaded only for the skill the task needs.
Level 3: scripts/ and extra files are read or run only when a step says so.

Run:  python session3/s3_01_skill_loader.py "Book a meeting with An and Binh on Friday"
      add --real to let the real model choose the skill from the descriptions
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.llm import REAL, chat, mode, tokens  # noqa: E402

SKILLS = Path(__file__).with_name("skills")


def read_skill(path):
    text = path.read_text()
    meta = dict(re.findall(r"^(name|description): (.+)$", text, re.M))
    return meta, text.split("---", 2)[2].strip()


def catalog():
    return {m["name"]: (m["description"], p) for p in SKILLS.glob("*/SKILL.md") for m, _ in [read_skill(p)]}


def pick(task, cat):
    """Offline: match words of the task against each description. --real: the LLM chooses."""
    if REAL:
        listing = "\n".join(f"- {n}: {d}" for n, (d, _) in cat.items())
        r = chat([{"role": "system", "content": "Pick the ONE skill that fits the task. "
                   "Reply with the skill name only, or 'none'.\n" + listing},
                  {"role": "user", "content": task}])
        name = (r["content"] or "none").strip().strip("`'\". ")
        return name if name in cat else None
    words = set(re.findall(r"\w+", task.lower()))
    score = {n: len(words & set(re.findall(r"\w+", d.lower()))) for n, (d, _) in cat.items()}
    return max(score, key=score.get)


if __name__ == "__main__":
    task = sys.argv[1] if len(sys.argv) > 1 else "Book a meeting with An and Binh on Friday"
    print("mode:", mode())
    cat = catalog()
    level1 = "\n".join(f"- {n}: {d}" for n, (d, _) in cat.items())
    print(f"LEVEL 1 - system prompt lists {len(cat)} skills ({tokens(level1)} tokens):\n{level1}\n")
    name = pick(task, cat)
    if not name:
        print(f"task: {task!r} -> no skill fits, nothing else is loaded")
        sys.exit()
    _, body = read_skill(cat[name][1])
    print(f"task: {task!r} -> load skill '{name}'")
    print(f"LEVEL 2 - SKILL.md body ({tokens(body)} tokens) enters the context:\n{body[:400]}...\n")
    scripts = list(cat[name][1].parent.glob("scripts/*.py"))
    print("LEVEL 3 - files used only when a step needs them:", [s.name for s in scripts] or "none")
