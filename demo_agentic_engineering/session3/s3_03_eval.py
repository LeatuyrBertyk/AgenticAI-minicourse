"""Demo 3.3 - Eval set, repeated runs (k) and regression between two versions.

Agents are not deterministic, so each case runs k times. We compare skill version
a1f3 with b7d0 (b7d0 changed the skill description). A change is kept only if it
fixes something without breaking a case that used to pass.

Run:  python session3/s3_03_eval.py
"""
import json
import random
from pathlib import Path

CASES = json.loads(Path(__file__).with_name("cases.json").read_text())
K = 5
# Stand-in for running the real agent: probability that each case passes, per version.
PASS_RATE = {
    "a1f3": {"c01": 1.0, "c02": 1.0, "c03": 0.6, "c04": 1.0, "c05": 1.0, "c06": 0.4, "c07": 1.0},
    "b7d0": {"c01": 1.0, "c02": 1.0, "c03": 1.0, "c04": 1.0, "c05": 1.0, "c06": 1.0, "c07": 0.0},
}


def run_case(version, case, rng):
    return rng.random() < PASS_RATE[version][case["id"]]


def evaluate(version, seed=7):
    rng = random.Random(seed)
    return {c["id"]: sum(run_case(version, c, rng) for _ in range(K)) for c in CASES}


if __name__ == "__main__":
    a, b = evaluate("a1f3"), evaluate("b7d0")
    print(f"{'case':5} {'a1f3':>6} {'b7d0':>6}  verdict")
    for c in CASES:
        i = c["id"]
        verdict = ("REGRESSION" if a[i] == K and b[i] < K else
                   "fixed" if a[i] < K and b[i] == K else "flaky" if b[i] not in (0, K) else "")
        print(f"{i:5} {a[i]:>4}/{K} {b[i]:>4}/{K}  {verdict}")
    for v, r in (("a1f3", a), ("b7d0", b)):
        print(f"{v}: pass^k (all {K} runs pass) = {sum(x == K for x in r.values())}/{len(CASES)} cases")
    print("decision: b7d0 fixes c03, c06 but breaks c07 (skill now fires on 'move') -> fix description, rerun")
