"""Demo 4.1 - A tiny RAG pipeline: chunk -> index -> hybrid search (BM25 + dense, RRF) -> answer with citations.

No vector DB and no embedding API: the "dense" retriever uses a toy hashed bag-of-words
vector so the demo runs offline. Swap `embed()` for a real embedding model in your project.

Run:  python session4/s4_01_rag_mini.py "Can I return a FINAL-SALE item?"
      python session4/s4_01_rag_mini.py "Which size for BN-RUN-02?"
      add --real to let the real model write the cited answer
"""
import math
import re
import sys
import zlib
from pathlib import Path as _P

sys.path.insert(0, str(_P(__file__).resolve().parents[1]))
from common.llm import chat, mode  # noqa: E402
from collections import Counter
from pathlib import Path

DOCS = Path(__file__).with_name("docs")


def chunk(text, size=2, overlap=1):
    """Chunk by sentences: `size` sentences per chunk, `overlap` shared with the previous one."""
    body = " ".join(l for l in text.splitlines() if not l.startswith("#"))   # drop headings
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", body) if s.strip()]
    step = size - overlap
    return [" ".join(sents[i:i + size]) for i in range(0, max(1, len(sents) - overlap), step)]


STOP = set("a an the i my is are can do does to of for in on with and or it be your you what which how "
           "where when if must".split())


def tok(s):
    return [t for t in re.findall(r"[a-z0-9-]+", s.lower()) if t not in STOP]


def load():
    chunks = []
    for p in sorted(DOCS.glob("*.md")):
        for i, c in enumerate(chunk(p.read_text())):
            chunks.append({"id": f"{p.stem}#{i}", "text": c})   # chunk = text + metadata
    return chunks


def bm25(query, chunks, k1=1.5, b=0.75):
    docs = [tok(c["text"]) for c in chunks]
    avg = sum(map(len, docs)) / len(docs)
    df = Counter(t for d in docs for t in set(d))
    scores = []
    for d in docs:
        tf = Counter(d)
        s = sum(math.log(1 + (len(docs) - df[t] + .5) / (df[t] + .5)) * tf[t] * (k1 + 1)
                / (tf[t] + k1 * (1 - b + b * len(d) / avg)) for t in tok(query) if t in tf)
        scores.append(s)
    return scores


def embed(text, dim=256):
    """Toy embedding: hashed character 3-grams, so 'refund' and 'refunds' end up close."""
    v = [0.0] * dim
    for t in tok(text):
        w = f"#{t}#"
        for i in range(len(w) - 2):
            v[zlib.crc32(w[i:i + 3].encode()) % dim] += 1
    n = math.sqrt(sum(x * x for x in v)) or 1
    return [x / n for x in v]


def dense(query, chunks):
    q = embed(query)
    return [sum(a * b for a, b in zip(q, embed(c["text"]))) for c in chunks]


def rank(scores):
    return sorted(range(len(scores)), key=lambda i: -scores[i])


def rrf(*rankings, k=60):
    """Reciprocal Rank Fusion: combine ranks, not raw scores (the scales differ)."""
    fused = Counter()
    for r in rankings:
        for pos, i in enumerate(r):
            fused[i] += 1 / (k + pos + 1)
    return [i for i, _ in fused.most_common()]


def search(query, chunks, mode="hybrid", top=3):
    if mode == "bm25":
        order = rank(bm25(query, chunks))
    elif mode == "dense":
        order = rank(dense(query, chunks))
    else:
        order = rrf(rank(bm25(query, chunks)), rank(dense(query, chunks)))
    return [chunks[i] for i in order[:top]]


def answer(query, hits):
    """Grounded prompt: answer ONLY from the sources and cite them."""
    context = "\n".join(f"[{h['id']}] {h['text']}" for h in hits)
    prompt = (f"Answer using only the sources below. Cite like [return_policy#2]. "
              f"If the sources do not contain the answer, say you don't know.\n\n{context}\n\nQ: {query}")
    fake = lambda m, t: {"content": f"{hits[0]['text']} [{hits[0]['id']}]", "tool_calls": []}  # noqa: E731
    return prompt, chat([{"role": "user", "content": prompt}], fake=fake)["content"]


if __name__ == "__main__":
    q = sys.argv[1] if len(sys.argv) > 1 else "Can I return a FINAL-SALE item?"
    chunks = load()
    print(f"{len(chunks)} chunks indexed from {len(list(DOCS.glob('*.md')))} docs\n")
    for how in ("bm25", "dense", "hybrid"):
        print(f"{how:6}:", [h["id"] for h in search(q, chunks, how)])
    prompt, ans = answer(q, search(q, chunks))
    print("\nprompt sent to the model:\n" + prompt + f"\n\nanswer ({mode()}):", ans)
    cited = re.findall(r"\[([a-z_]+#\d+)\]", ans)
    print("citations check:", "OK" if cited and all(c in {h["id"] for h in search(q, chunks)} for c in cited)
          else f"FAIL {cited}")
