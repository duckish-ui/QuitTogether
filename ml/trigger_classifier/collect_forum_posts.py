"""Collect real craving descriptions from public quit-smoking forums, for labeling.

This gives the trigger classifier a test set of real people's words before the
app has its own notes. Posts are only used to *evaluate* the classifier: the
CSV stays on your machine (git-ignored) and is never redistributed.

Uses Reddit's official API through PRAW (read-only). One-time setup, free:

1. Sign in to Reddit, open https://www.reddit.com/prefs/apps and click
   "create another app". Pick **script**, any name, redirect uri
   http://localhost:8080. Note the client id (under the app name) and secret.
2. Set them as environment variables (never commit or paste them):
       REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET
3. Run:
       pip install praw
       python trigger_classifier/collect_forum_posts.py --out data/labels/forum_notes.csv

What gets stored per note: a random id, a short excerpt (the sentences around
the first craving word, 8-80 words), and the post's permalink so you can read
the context while labeling. No usernames. URLs, u/ handles, emails and phone
numbers are scrubbed from the excerpt.

Then label with ``trigger_classifier/label.py`` and score with ``classify.py``.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import random
import re
from pathlib import Path

import pandas as pd

SUBREDDITS = ["stopsmoking", "QuitVaping"]
CRAVING = re.compile(
    r"\b(crav\w*|urges?|tempt\w*|relaps\w*|slipp?ed|slip|caved|gave in|"
    r"bummed|bought a pack|had a (cig|cigarette|smoke|puff|hit)|smoked|vaped|"
    r"wanted (a|to) (cig|cigarette|smoke|vape))\b",
    re.I,
)
SCRUB = [
    (re.compile(r"https?://\S+|www\.\S+"), "[link]"),
    (re.compile(r"\b/?u/[A-Za-z0-9_-]+"), "[user]"),
    (re.compile(r"\S+@\S+\.\w+"), "[email]"),
    (re.compile(r"\+?\d[\d\s().-]{7,}\d"), "[number]"),
]
SENT = re.compile(r"(?<=[.!?])\s+|\n+")


def scrub(text: str) -> str:
    for pat, rep in SCRUB:
        text = pat.sub(rep, text)
    return re.sub(r"\s+", " ", text).strip()


def excerpt(text: str, min_words: int = 8, max_words: int = 80) -> str | None:
    """The sentence with the first craving word, plus one sentence either side."""
    sents = [s.strip() for s in SENT.split(text) if s.strip()]
    for i, s in enumerate(sents):
        if CRAVING.search(s):
            out = " ".join(sents[max(i - 1, 0): i + 2])
            words = out.split()
            if len(words) < min_words:
                return None
            return scrub(" ".join(words[:max_words]))
    return None


def collect(n_target: int, per_sub: int, seed: int) -> pd.DataFrame:
    import praw

    reddit = praw.Reddit(
        client_id=os.environ["REDDIT_CLIENT_ID"],
        client_secret=os.environ["REDDIT_CLIENT_SECRET"],
        user_agent="quittogether-trigger-eval/0.1 (read-only research script)",
    )
    reddit.read_only = True
    rows, seen = [], set()
    for sub in SUBREDDITS:
        sr = reddit.subreddit(sub)
        for listing in (sr.new(limit=per_sub), sr.top(time_filter="year", limit=per_sub)):
            for post in listing:
                if post.over_18 or not post.is_self:
                    continue
                ex = excerpt(f"{post.title}. {post.selftext or ''}")
                if not ex:
                    continue
                key = hashlib.sha1(ex.lower().encode()).hexdigest()[:10]
                if key in seen:
                    continue
                seen.add(key)
                rows.append({"note_id": f"f{key}", "note": ex,
                             "source": f"https://www.reddit.com{post.permalink}", "label": ""})
    random.Random(seed).shuffle(rows)
    return pd.DataFrame(rows[:n_target], columns=["note_id", "note", "source", "label"])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=Path("data/labels/forum_notes.csv"))
    p.add_argument("--n", type=int, default=150, help="notes to keep (label ~100 after skips)")
    p.add_argument("--per-sub", type=int, default=400, help="posts to scan per listing")
    p.add_argument("--seed", type=int, default=0)
    a = p.parse_args()
    if a.out.exists():
        raise SystemExit(f"{a.out} exists; it may hold your labels. Pick another --out or move it.")
    df = collect(a.n, a.per_sub, a.seed)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(a.out, index=False)
    print(f"wrote {len(df)} excerpts -> {a.out} (git-ignored; do not commit or share)")


if __name__ == "__main__":
    main()
