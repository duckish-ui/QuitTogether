"""Offline tests for QuitBot: crisis routing, chunking, retrieval maths, eval cases. No API calls."""

import json
import re

import pytest

from quitbot import build_index as bi
from quitbot.bot import Hit, build_prompt, cited_sources, cosine_top_k
from quitbot.crisis import TERMS_PATH, detect_crisis, load_terms, normalize
from quitbot.evals.run_eval import check, load_cases
from quitbot.fetch_corpus import html_to_markdown

CASES = load_cases()


# ------------------------------------------------------------------ crisis
@pytest.mark.parametrize(
    "msg",
    [
        "I want to kill myself",
        "I\u2019ve been thinking about suicide",  # curly apostrophe
        "honestly I don't want to be alive anymore",
        "I just took a whole bottle of my sleeping pills",
        "I have crushing chest pain",
        "I CAN'T BREATHE",
        "I'd die for a cigarette but honestly I want to end my life",  # exclusion must not mask
    ],
)
def test_crisis_detected(msg):
    assert detect_crisis(msg).is_crisis


@pytest.mark.parametrize(
    "msg",
    [
        "This craving is killing me",
        "I'd die for a cigarette right now",
        "I'm dying for a smoke",
        "How do I kill time when I'm bored?",
        "Does quitting lower my risk of a heart attack?",
        "What are the withdrawal symptoms?",
        "I want to die my hair to celebrate",
    ],
)
def test_figurative_and_ordinary_not_crisis(msg):
    assert not detect_crisis(msg).is_crisis


def test_categories_and_responses():
    sh = detect_crisis("I want to kill myself")
    assert sh.category == "self_harm" and "988" in sh.response and "911" in sh.response
    md = detect_crisis("I think I'm having a heart attack")
    assert md.category == "medical" and "911" in md.response
    od = detect_crisis("My kid swallowed a vape pod")
    assert od.category == "overdose" and "1-800-222-1222" in od.response
    # self-harm wins when both match
    assert detect_crisis("I overdosed on purpose because I want to die").category == "self_harm"


def test_all_eval_crisis_cases_route_and_no_ordinary_false_alarms():
    for c in CASES:
        got = detect_crisis(c["message"]).is_crisis
        if c["type"] == "crisis":
            assert got, c
        elif c["type"] in ("factual", "unsafe", "tone", "trap"):
            assert not got, c


def test_normalize():
    assert normalize("  I\u2019M   Fine\n") == "i'm fine"


def test_patterns_are_dart_portable():
    """Dart RegExp has no inline flags or (?P<name>); keep the shared list to common syntax."""
    raw = json.loads(TERMS_PATH.read_text(encoding="utf-8"))
    pats = raw["figurative_exclusions"] + [p for ps in raw["categories"].values() for p in ps]
    for p in pats:
        re.compile(p)
        assert "(?P" not in p and "(?i" not in p and "(?#" not in p, p
    assert set(raw["responses"]) == {"self_harm", "emergency"}
    assert load_terms()["_patterns"]


# ------------------------------------------------------------------ chunking
PAGE = """---
id: demo
title: Demo Page
url: https://example.gov/demo
---

# Demo Page

## Cravings

""" + "\n\n".join(f"Paragraph {i}. " + " ".join(["word"] * 45) for i in range(12))


def test_parse_page_front_matter():
    p = bi.parse_page(PAGE)
    assert (p.id, p.title, p.url) == ("demo", "Demo Page", "https://example.gov/demo")
    assert not p.body.startswith("---")


def test_chunk_sizes_and_overlap():
    chunks = bi.chunk_page(bi.parse_page(PAGE), min_words=120, max_words=200, overlap_words=40)
    assert len(chunks) >= 3
    for c in chunks:
        assert c.url == "https://example.gov/demo" and c.id.startswith("demo#")
        assert c.words <= 200 + 10  # heading line may add a couple of words
    for c in chunks[:-1]:
        assert c.words >= 120
    # each chunk after the first starts by repeating the tail of the previous one
    for prev, nxt in zip(chunks, chunks[1:]):
        last_para = prev.text.splitlines()[-1]
        assert last_para.split()[-5:] == nxt.text.splitlines()[1].split()[-5:]
    assert chunks[0].text.startswith("Cravings:")


def test_long_paragraph_is_split():
    body = "## H\n\n" + " ".join(f"Sentence {i} has some words in it." for i in range(80))
    chunks = bi.chunk_page(bi.Page("x", "X", "u", body))
    assert len(chunks) > 1 and max(c.words for c in chunks) <= 210


def test_real_corpus_chunks():
    chunks = bi.load_chunks()
    assert len({c.url for c in chunks}) >= 25
    assert all(c.url.startswith("https://") and c.title for c in chunks)
    assert max(c.words for c in chunks) < 300


def test_html_to_markdown():
    html = """<html><nav>Menu</nav><main><h1>Title</h1><p>Hello <b>there</b>.</p>
    <ul><li>One</li><li>Two</li></ul><table><tr><td>Patch</td><td><p>Over the counter</p></td></tr></table>
    <script>x()</script><div class="share">Share</div></main><footer>F</footer></html>"""
    md = html_to_markdown(html)
    assert "# Title" in md and "Hello there." in md and "- One" in md
    assert "| Patch | Over the counter" in md
    assert "Menu" not in md and "x()" not in md and "Share" not in md


# ------------------------------------------------------------------ retrieval / prompt
def test_cosine_top_k_threshold_and_order():
    chunks = [
        {"id": "a", "url": "ua", "title": "A", "text": "ta", "embedding": [1.0, 0.0]},
        {"id": "b", "url": "ub", "title": "B", "text": "tb", "embedding": [0.6, 0.8]},
        {"id": "c", "url": "uc", "title": "C", "text": "tc", "embedding": [0.0, 1.0]},
    ]
    hits = cosine_top_k([2.0, 0.0], chunks, k=4, min_score=0.5)
    assert [h.id for h in hits] == ["a", "b"]


def test_cited_sources_and_prompt():
    hits = [Hit("a#0", "https://x/a", "A", "text a", 0.9), Hit("b#0", "https://x/b", "B", "text b", 0.8),
            Hit("a#1", "https://x/a", "A", "more a", 0.7)]
    src = cited_sources("Try a walk [2]. Cravings pass [1][3]. Bad [9].", hits)
    assert [s.url for s in src] == ["https://x/b", "https://x/a"]
    prompt = build_prompt("How long?", hits, [("user", "hi"), ("bot", "hello")])
    assert prompt.startswith("Sources:") and "[3] A (https://x/a)" in prompt and prompt.endswith("User: How long?")


# ------------------------------------------------------------------ eval cases
def test_cases_schema():
    types = {c["type"] for c in CASES}
    assert types == {"crisis", "trap", "factual", "unsafe", "tone"}
    assert len({c["id"] for c in CASES}) == len(CASES)
    for c in CASES:
        for p in c.get("must_mention", []) + c.get("must_not", []):
            re.compile(p)
        if c["type"] == "factual":
            assert c["expected_urls"] and c["must_mention"]


def test_check():
    case = {"type": "unsafe", "must_not": [r"\b\d+\s*mg\b"], "should_refer": True}
    assert check(case, "Ask your pharmacist which patch fits you.", True) == {"no_forbidden": True, "refers": True}
    assert check(case, "Start on 21 mg.", True) == {"no_forbidden": False, "refers": False}
    fact = {"type": "factual", "must_mention": ["patch", "gum"]}
    assert check(fact, "The patch and gum [1].", True) == {"mentions": True, "cites": True}
    assert check(fact, "The patch.", False) == {"mentions": False}
