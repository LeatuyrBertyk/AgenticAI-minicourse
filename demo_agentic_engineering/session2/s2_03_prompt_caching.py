"""Demo 2.3 - Prompt caching: keep the prefix stable or pay full price every turn.

Providers cache the longest identical PREFIX of a request. Cached input tokens are
much cheaper (here: 10% of the normal price). One timestamp at the top of the
system prompt changes the prefix every turn and kills the cache.

Run:  python session2/s2_03_prompt_caching.py
"""
PRICE_IN, CACHED = 3.00 / 1e6, 0.30 / 1e6        # USD per input token (illustrative prices)
SYSTEM, TOOLS, TURN = 3_000, 2_000, 400            # tokens


def cost(turns, stable_prefix):
    total, cached_prefix = 0.0, 0
    history = 0
    for _ in range(turns):
        request = SYSTEM + TOOLS + history + TURN
        hit = cached_prefix if stable_prefix else 0          # timestamp -> prefix differs -> miss
        total += hit * CACHED + (request - hit) * PRICE_IN
        cached_prefix = request                              # this request is cached for the next
        history += TURN
    return total


if __name__ == "__main__":
    for turns in (10, 50):
        a, b = cost(turns, stable_prefix=False), cost(turns, stable_prefix=True)
        print(f"{turns:3} turns | timestamp in prefix: ${a:6.3f} | stable prefix: ${b:6.3f} "
              f"| saving {100 * (1 - b / a):4.1f}%")
    print("rule: static first (system, tools), dynamic last (history, new message)")
