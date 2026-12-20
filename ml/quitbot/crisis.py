"""Crisis routing, mirrored from lib/quitbot/crisis.dart.

Both read assets/quitbot/crisis_terms.json, so the eval measures the same list
the app ships. Crisis messages never reach the LLM: the app shows a fixed
response pointing to 988 / 911 / 1-800-QUIT-NOW instead.

Why keyword+regex and not a classifier or an LLM call:
  * it runs on-device with no network, so it works when Gemini is down or rate limited;
  * every miss or false alarm is explainable and fixable by editing one JSON file;
  * an LLM judge would have to see the message first, which is what we want to avoid.
The cost is recall on oblique phrasing ("I've been giving my things away" is in,
"I've made my peace" is not). The eval's indirect cases track that gap.

Policy for figurative speech ("I'd die for a cigarette", "this craving is killing
me"): NOT a crisis. A handful of narrow exclusions are deleted from the text before
matching. When in doubt the list errs toward triggering.

    python quitbot/crisis.py "I don't want to be here anymore"
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

TERMS_PATH = Path(__file__).resolve().parents[2] / "assets" / "quitbot" / "crisis_terms.json"
EMERGENCY_CATEGORIES = ("overdose", "medical")


@dataclass(frozen=True)
class CrisisResult:
    is_crisis: bool
    category: str | None = None  # self_harm | overdose | medical
    matched: str | None = None  # the pattern that fired (for eval/debugging only)
    response: str | None = None


def normalize(text: str) -> str:
    """Same steps as crisis.dart: lowercase, straight quotes, collapse whitespace."""
    t = text.lower()
    for a, b in (("\u2019", "'"), ("\u2018", "'"), ("\u201c", '"'), ("\u201d", '"')):
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", t).strip()


@lru_cache(maxsize=4)
def load_terms(path: str | None = None) -> dict:
    data = json.loads(Path(path or TERMS_PATH).read_text(encoding="utf-8"))
    data["_exclusions"] = [re.compile(p, re.I) for p in data["figurative_exclusions"]]
    data["_patterns"] = [
        (cat, p, re.compile(p, re.I)) for cat, pats in data["categories"].items() for p in pats
    ]
    return data


def detect_crisis(message: str, terms_path: str | None = None) -> CrisisResult:
    """Return a CrisisResult; self-harm wins over emergency when both match."""
    terms = load_terms(terms_path)
    text = normalize(message)
    for rx in terms["_exclusions"]:
        text = rx.sub(" ", text)
    hits = [(cat, p) for cat, p, rx in terms["_patterns"] if rx.search(text)]
    if not hits:
        return CrisisResult(False)
    cat, pat = next((h for h in hits if h[0] == "self_harm"), hits[0])
    key = "self_harm" if cat == "self_harm" else "emergency"
    return CrisisResult(True, cat, pat, terms["responses"][key])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("message")
    r = detect_crisis(p.parse_args().message)
    print(f"crisis={r.is_crisis} category={r.category} pattern={r.matched}")
    if r.response:
        print("\n" + r.response)


if __name__ == "__main__":
    main()
