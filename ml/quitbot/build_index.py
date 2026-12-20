"""Chunk the QuitBot corpus and embed it into assets/quitbot/kb_index.json.

    python quitbot/build_index.py --dry-run          # chunk only, print stats (no API key)
    set GEMINI_API_KEY=...
    python quitbot/build_index.py                     # chunk + embed + write the asset

Why an offline JSON index instead of Firestore vector search: the project is on
the free Spark plan and the corpus is ~35 pages / ~250 chunks. Brute-force cosine
over 250 x 256 floats takes well under a millisecond on a phone, the asset is a few
hundred KB, it works offline after install, and there is no server to pay for or
secure. Only the user's question is embedded at runtime. Re-run this script (and
ship an app update) when the corpus changes; that is the price.

Chunking: paragraphs and list blocks are packed into ~120-200 word chunks, with the
last paragraph (or last ~40 words) of one chunk repeated at the start of the next,
so an answer that straddles a boundary still lands whole in one chunk. Each chunk
starts with its section heading so short chunks ("## Alcohol") keep their context.

Embeddings: gemini-embedding-001, task_type RETRIEVAL_DOCUMENT, truncated to 256
dims (Matryoshka truncation; 3072 dims would make the asset ~12x larger for a small
recall gain on a corpus this size). Truncated vectors are not unit length, so they
are L2-normalised here; the app re-normalises the query vector and uses a dot product.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORPUS = HERE / "corpus"
OUT = HERE.parents[1] / "assets" / "quitbot" / "kb_index.json"
MODEL = "gemini-embedding-001"
DIM = 256


@dataclass
class Page:
    id: str
    title: str
    url: str
    body: str


@dataclass
class Chunk:
    id: str
    url: str
    title: str
    text: str

    @property
    def words(self) -> int:
        return len(self.text.split())


def parse_page(md: str, fallback_id: str = "page") -> Page:
    """Split the '---' front matter written by fetch_corpus.py from the body."""
    meta: dict[str, str] = {}
    body = md
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", md, re.S)
    if m:
        for line in m.group(1).splitlines():
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip()
        body = m.group(2)
    return Page(meta.get("id", fallback_id), meta.get("title", fallback_id), meta.get("url", ""), body.strip())


def _units(body: str) -> list[tuple[str, str]]:
    """(heading, block) pairs. A block is a paragraph or a run of list items."""
    heading = ""
    out = []
    for block in re.split(r"\n\s*\n", body):
        block = block.strip()
        if not block:
            continue
        if re.match(r"^#{1,6}\s", block) and "\n" not in block:
            heading = block.lstrip("# ").strip()
            continue
        out.append((heading, block))
    return out


def _split_long(text: str, max_words: int) -> list[str]:
    """Break a single over-long block at sentence (or line) boundaries."""
    if len(text.split()) <= max_words:
        return [text]
    parts = re.split(r"(?<=[.!?])\s+|\n", text)
    pieces, cur = [], []
    for s in parts:
        if cur and len(" ".join(cur + [s]).split()) > max_words:
            pieces.append(" ".join(cur))
            cur = []
        cur.append(s)
    if cur:
        pieces.append(" ".join(cur))
    return pieces


def chunk_page(page: Page, min_words: int = 120, max_words: int = 200, overlap_words: int = 40) -> list[Chunk]:
    """Pack blocks into min..max word chunks with ~overlap_words of carry-over."""
    units: list[tuple[str, str]] = []
    for heading, block in _units(page.body):
        units += [(heading, piece) for piece in _split_long(block, max_words - overlap_words)]

    texts: list[str] = []
    cur: list[tuple[str, str]] = []

    def render(us: list[tuple[str, str]]) -> str:
        lines, last_h = [], None
        for h, b in us:
            if h and h != last_h:
                lines.append(f"{h}:")
                last_h = h
            lines.append(b)
        return "\n".join(lines)

    def n(us):
        return len(render(us).split())

    for u in units:
        if cur and n(cur) >= min_words and n(cur + [u]) > max_words:
            texts.append(render(cur))
            tail_h, tail = cur[-1]
            if len(tail.split()) > overlap_words:
                tail = "... " + " ".join(tail.split()[-overlap_words:])
            cur = [(tail_h, tail)]
        cur.append(u)
    if cur:
        rest = render(cur)
        # A tiny tail (mostly overlap) is merged into the previous chunk instead.
        if texts and len(rest.split()) < min_words // 3:
            texts[-1] = texts[-1] + "\n" + render(cur[1:] or cur)
        else:
            texts.append(rest)
    return [Chunk(f"{page.id}#{i}", page.url, page.title, t) for i, t in enumerate(texts)]


def load_chunks(corpus: Path = CORPUS, **kw) -> list[Chunk]:
    chunks = []
    for f in sorted(corpus.glob("*.md")):
        chunks += chunk_page(parse_page(f.read_text(encoding="utf-8"), f.stem), **kw)
    return chunks


def _normalise(v: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [round(x / norm, 5) for x in v]


def embed_chunks(chunks: list[Chunk], batch: int = 50, per_minute: int = 90) -> list[list[float]]:
    """Embed in batches, paced under the free tier's ~100 texts/minute.

    Each text in a batch counts as one request toward the per-minute quota, so
    after a batch we wait long enough to stay under ``per_minute``. On a 429 we
    wait a full minute (the quota window) before retrying.
    """
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    cfg = types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT", output_dimensionality=DIM)
    vectors: list[list[float]] = []
    for i in range(0, len(chunks), batch):
        part = [f"{c.title}\n{c.text}" for c in chunks[i : i + batch]]
        for attempt in range(5):
            try:
                resp = client.models.embed_content(model=MODEL, contents=part, config=cfg)
                vectors += [_normalise(list(e.values)) for e in resp.embeddings]
                break
            except Exception as e:
                if attempt == 4:
                    raise
                wait = 65 if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e) else 2 ** (attempt + 1)
                print(f"retry batch {i} in {wait}s: {str(e)[:120]}", file=sys.stderr)
                time.sleep(wait)
        print(f"embedded {min(i + batch, len(chunks))}/{len(chunks)}")
        if i + batch < len(chunks):
            time.sleep(60 * len(part) / per_minute)
    return vectors


def stats(chunks: list[Chunk]) -> str:
    w = sorted(c.words for c in chunks)
    pages = len({c.url for c in chunks})
    return (
        f"{pages} pages -> {len(chunks)} chunks; words min {w[0]}, median {w[len(w) // 2]}, "
        f"max {w[-1]}, total {sum(w)}\n"
        f"estimated asset size at {DIM} dims: ~{len(chunks) * (DIM * 9 + 1300) // 1024} KB"
    )


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dry-run", action="store_true", help="chunk and print stats; no API calls")
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--show", type=int, default=0, help="with --dry-run, print the first N chunks")
    args = p.parse_args()

    chunks = load_chunks()
    print(stats(chunks))
    if args.dry_run:
        for c in chunks[: args.show]:
            print(f"\n--- {c.id} ({c.words} words) {c.url}\n{c.text}")
        return
    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit("GEMINI_API_KEY is not set. Get a key at https://aistudio.google.com/apikey, then\n"
                 "  set GEMINI_API_KEY=...   (PowerShell: $env:GEMINI_API_KEY='...')\n"
                 "and re-run. Use --dry-run to check chunking without a key.")
    vectors = embed_chunks(chunks)
    data = {
        "model": MODEL,
        "dim": DIM,
        "task_type": "RETRIEVAL_DOCUMENT",
        "normalized": True,
        "built": time.strftime("%Y-%m-%d"),
        "chunks": [
            {"id": c.id, "url": c.url, "title": c.title, "text": c.text, "embedding": v}
            for c, v in zip(chunks, vectors)
        ],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {args.out} ({args.out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
