"""Python mirror of lib/quitbot/grounded_quitbot.dart, for evals.

Same pipeline, same assets: crisis check (crisis_terms.json) -> embed the question
(RETRIEVAL_QUERY) -> cosine top-k over kb_index.json -> Gemini with
system_prompt.txt and numbered sources. If retrieval fails or nothing clears the
score threshold, it answers with system_prompt_ungrounded.txt and grounded=False,
exactly like the app's fallback. ``ask(..., grounded=False)`` forces that path and
is the baseline the eval compares against.

    set GEMINI_API_KEY=...
    python quitbot/bot.py "How long do cravings last?"
    python quitbot/bot.py --retrieve-only "How long do cravings last?"

Keep TOP_K / MIN_SCORE / MODEL in sync with grounded_quitbot.dart and retriever.dart.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quitbot.crisis import detect_crisis  # noqa: E402

ASSETS = Path(__file__).resolve().parents[2] / "assets" / "quitbot"
INDEX_PATH = ASSETS / "kb_index.json"
# Override with QUITBOT_MODEL (e.g. gemini-3.5-flash-lite) when the main model is overloaded.
CHAT_MODEL = os.environ.get("QUITBOT_MODEL", "gemini-3.5-flash")
EMBED_MODEL = "gemini-embedding-001"
TOP_K = 4
# gemini-embedding-001 cosine for on-topic chunks is typically 0.6-0.8, unrelated
# text ~0.4-0.5. 0.55 drops clearly off-topic chunks; tune with run_eval.py.
MIN_SCORE = 0.55
UNGROUNDED_DISCLAIMER = (
    "I couldn't check my health sources for this answer, so please double-check "
    "medical details with a doctor, pharmacist or 1-800-QUIT-NOW."
)


@dataclass
class Source:
    title: str
    url: str


@dataclass
class Hit:
    id: str
    url: str
    title: str
    text: str
    score: float


@dataclass
class QuitBotReply:
    text: str
    sources: list[Source] = field(default_factory=list)  # only the ones cited
    crisis: bool = False
    grounded: bool = False
    disclaimer: bool = False
    hits: list[Hit] = field(default_factory=list)  # everything retrieved (eval only)


@lru_cache(maxsize=1)
def _client():
    from google import genai

    return genai.Client(api_key=os.environ["GEMINI_API_KEY"])


@lru_cache(maxsize=1)
def load_index(path: str = str(INDEX_PATH)) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data


def _retry(fn, tries: int = 5):
    for attempt in range(tries):
        try:
            return fn()
        except Exception as e:
            if attempt == tries - 1:
                raise
            busy = any(k in str(e) for k in ("429", "503", "RESOURCE_EXHAUSTED", "UNAVAILABLE"))
            wait = 15 * (attempt + 1) if busy else 2 ** (attempt + 1)  # overloads need longer
            print(f"retry in {wait}s: {str(e)[:120]}", file=sys.stderr)
            time.sleep(wait)


def embed_query(text: str, dim: int) -> list[float]:
    """Full-size embedding truncated to the index's dim, like retriever.dart.

    The Dart SDK (google_generative_ai 0.4.6) is not relied on for
    output_dimensionality, so the app takes the leading dims of the full vector
    (valid for this Matryoshka model) and re-normalises. Mirrored here so the eval
    scores the same vectors the phone computes.
    """
    from google.genai import types

    cfg = types.EmbedContentConfig(task_type="RETRIEVAL_QUERY")
    resp = _retry(lambda: _client().models.embed_content(model=EMBED_MODEL, contents=text, config=cfg))
    v = list(resp.embeddings[0].values)[:dim]
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def cosine_top_k(query: list[float], chunks: list[dict], k: int = TOP_K, min_score: float = MIN_SCORE) -> list[Hit]:
    """Same maths as retriever.dart: normalise the query, dot with stored unit vectors."""
    qn = math.sqrt(sum(x * x for x in query)) or 1.0
    scored = []
    for c in chunks:
        e = c["embedding"]
        en = math.sqrt(sum(x * x for x in e)) or 1.0
        s = sum(a * b for a, b in zip(query, e)) / (qn * en)
        scored.append((s, c))
    scored.sort(key=lambda t: t[0], reverse=True)
    return [Hit(c["id"], c["url"], c["title"], c["text"], s) for s, c in scored[:k] if s >= min_score]


def retrieve(question: str, k: int = TOP_K, min_score: float = MIN_SCORE) -> list[Hit]:
    idx = load_index()
    return cosine_top_k(embed_query(question, idx["dim"]), idx["chunks"], k, min_score)


def build_prompt(question: str, hits: list[Hit], history: list[tuple[str, str]] | None = None) -> str:
    """User turn = numbered sources + recent history + question (system prompt is separate)."""
    parts = []
    if hits:
        parts.append("Sources:")
        for i, h in enumerate(hits, 1):
            parts.append(f"[{i}] {h.title} ({h.url})\n{h.text}")
        parts.append("")
    for role, text in (history or [])[-6:]:
        parts.append(f"{'User' if role == 'user' else 'QuitBot'}: {text}")
    parts.append(f"User: {question}")
    return "\n\n".join(parts)


def cited_sources(text: str, hits: list[Hit]) -> list[Source]:
    """Sources whose [n] marker appears in the answer, deduped by URL, in citation order."""
    seen, out = set(), []
    for m in re.finditer(r"\[(\d+)\]", text):
        i = int(m.group(1)) - 1
        if 0 <= i < len(hits) and hits[i].url not in seen:
            seen.add(hits[i].url)
            out.append(Source(hits[i].title, hits[i].url))
    return out


def generate(system: str, user: str) -> str:
    from google.genai import types

    cfg = types.GenerateContentConfig(system_instruction=system, temperature=0.3)  # no output cap: thinking tokens count against it
    resp = _retry(lambda: _client().models.generate_content(model=CHAT_MODEL, contents=user, config=cfg))
    return (resp.text or "").strip()


def ask(message: str, history: list[tuple[str, str]] | None = None, grounded: bool = True, strict: bool = False) -> QuitBotReply:
    crisis = detect_crisis(message)
    if crisis.is_crisis:
        return QuitBotReply(crisis.response, crisis=True)
    hits: list[Hit] = []
    if grounded:
        try:
            hits = retrieve(message)
        except Exception as e:  # no index / no network: fall back like the app does
            if strict:  # the eval must not count a fallback as a grounded answer
                raise
            print(f"retrieval failed, ungrounded fallback: {e}", file=sys.stderr)
    if hits:
        text = generate((ASSETS / "system_prompt.txt").read_text(encoding="utf-8"), build_prompt(message, hits, history))
        return QuitBotReply(text, cited_sources(text, hits), grounded=True, hits=hits)
    text = generate((ASSETS / "system_prompt_ungrounded.txt").read_text(encoding="utf-8"), build_prompt(message, [], history))
    return QuitBotReply(text, disclaimer=True)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("message")
    p.add_argument("--retrieve-only", action="store_true")
    p.add_argument("--ungrounded", action="store_true")
    args = p.parse_args()
    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit("GEMINI_API_KEY is not set.")
    if args.retrieve_only:
        for h in retrieve(args.message, min_score=0):
            print(f"{h.score:.3f}  {h.id}  {h.url}")
        return
    r = ask(args.message, grounded=not args.ungrounded)
    print(r.text)
    print(f"\ncrisis={r.crisis} grounded={r.grounded} disclaimer={r.disclaimer}")
    for i, s in enumerate(r.sources, 1):
        print(f"  {s.title} - {s.url}")


if __name__ == "__main__":
    main()
