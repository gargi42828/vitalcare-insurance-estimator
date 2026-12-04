"""Small, dependency-light RAG pipeline for VitalCare.

Retrieval : TF-IDF (word + bigram) over a curated knowledge base, cosine similarity.
Generation: if ANTHROPIC_API_KEY is set, a grounded answer is generated from the
            retrieved passages only. Otherwise an extractive answer is returned.
Either way the answer cites the passages it was built from.
"""
import json
import os
import re
import urllib.request
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

KB_PATH = Path(__file__).resolve().parent / "knowledge" / "insurance_knowledge.json"
MIN_SCORE = 0.08
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")

with open(KB_PATH, encoding="utf-8") as fh:
    DOCS = json.load(fh)

_STOP = set(ENGLISH_STOP_WORDS) | {"does", "work", "works", "use", "used", "mean", "means"} - {"work"}
_TOKEN = re.compile(r"[a-z0-9]+")


def _stem(w):
    for suf in ("ing", "es", "s", "ed"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def _analyze(text):
    toks = [_stem(t) for t in _TOKEN.findall(text.lower()) if t not in _STOP]
    return toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]


_vec = TfidfVectorizer(analyzer=_analyze, sublinear_tf=True)
_matrix = _vec.fit_transform([f"{d['title']}. " * 4 + d['text'] for d in DOCS])


def retrieve(query, k=3):
    q = _vec.transform([query])
    scores = (_matrix @ q.T).toarray().ravel()
    order = np.argsort(scores)[::-1][:k]
    return [(DOCS[i], float(scores[i])) for i in order if scores[i] >= MIN_SCORE]


def _extractive(query, hits):
    q_terms = set(_analyze(query))
    best = []
    top = hits[0][1]
    for doc, sc in hits[:2]:
        if sc < top * 0.7:
            continue
        sentences = SENT_SPLIT.split(doc["text"])
        ranked = sorted(sentences, key=lambda s: -len(q_terms & set(_analyze(s))))
        best.append(" ".join(ranked[:2]) if len(sentences) > 2 else doc["text"])
    return " ".join(best)


def _llm(query, hits, estimate):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    context = "\n\n".join(f"[{d['title']}] {d['text']}" for d, _ in hits)
    extra = f"\nThe user's current estimate is ${estimate:,.0f} per year." if estimate else ""
    body = {
        "model": os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5"),
        "max_tokens": 350,
        "system": ("You are VitalCare's assistant. Answer ONLY from the provided context in 2-4 "
                   "plain sentences. If the context does not answer, say you don't know. "
                   "Never give medical or financial advice." + extra),
        "messages": [{"role": "user", "content": f"Context:\n{context}\n\nQuestion: {query}"}],
    }
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
        headers={"content-type": "application/json", "x-api-key": key,
                 "anthropic-version": "2023-06-01"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.load(r)["content"][0]["text"].strip()
    except Exception:
        return None


def answer(query, estimate=None):
    query = (query or "").strip()[:300]
    if len(query) < 3:
        raise ValueError("Please type a question.")
    hits = retrieve(query)
    if not hits:
        return {"answer": "I can only answer questions about insurance costs and how this estimator works. "
                          "Try asking about smoking, BMI, deductibles or how the model works.",
                "sources": [], "mode": "none"}
    text = _llm(query, hits, estimate)
    mode = "generated"
    if text is None:
        text, mode = _extractive(query, hits), "extractive"
    return {"answer": text, "mode": mode,
            "sources": [{"title": d["title"], "score": round(s, 2)} for d, s in hits]}
