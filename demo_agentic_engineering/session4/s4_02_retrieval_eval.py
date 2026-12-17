"""Demo 4.2 - Measure retrieval before tuning the prompt: recall@k on a small golden set.

Run:  python session4/s4_02_retrieval_eval.py
"""
from s4_01_rag_mini import load, search

GOLDEN = [  # question -> chunk id that contains the answer
    ("Can I return a FINAL-SALE item?", "return_policy#2"),
    ("How many days until my refund arrives?", "return_policy#2"),
    ("Is exchanging for another size free?", "return_policy#0"),
    ("Must the box be kept for a return?", "return_policy#1"),
    ("How long is delivery outside Ho Chi Minh City?", "shipping#0"),
    ("Where do I track BN1024?", "shipping#2"),
    ("Which size for BN-RUN-02?", "size_guide#0"),
    ("My foot is 25 cm long, which EU size?", "size_guide#1"),
]

if __name__ == "__main__":
    chunks = load()
    for k in (1, 3):
        row = []
        for mode in ("bm25", "dense", "hybrid"):
            hit = sum(any(h["id"] == gold for h in search(q, chunks, mode, top=k)) for q, gold in GOLDEN)
            row.append(f"{mode}={hit}/{len(GOLDEN)}")
        print(f"recall@{k}: " + "  ".join(row))
