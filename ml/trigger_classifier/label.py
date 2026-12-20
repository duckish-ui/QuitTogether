"""Hand-label craving notes in the terminal, one at a time. Saves after every answer.

    python trigger_classifier/label.py data/labels/forum_notes.csv

Keys:  1 stress   2 social   3 alcohol   4 boredom   5 after_meals   6 other
       s skip (not about a craving, or you can't tell)   b back   q quit

Label **before** running Gemini on the file, so its answers can't sway you.
Read LABELING_GUIDE.md once first; consistent rules matter more than speed.
Quit any time; running it again resumes at the first unlabeled note.
"""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qt_ml import TRIGGERS  # noqa: E402

KEYS = {str(i + 1): t for i, t in enumerate(TRIGGERS)} | {"s": "skip"}


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    path = Path(sys.argv[1])
    df = pd.read_csv(path, dtype=str).fillna("")
    todo = [i for i in range(len(df)) if not df.at[i, "label"]]
    if not todo:
        print("Everything is labeled.")
    pos = 0
    while pos < len(todo):
        i = todo[pos]
        done = int((df["label"].isin(TRIGGERS)).sum())
        print("\n" + "=" * 72)
        print(f"note {i + 1}/{len(df)} · {done} labeled · {len(todo) - pos} to go")
        print(textwrap.fill(df.at[i, "note"], 72))
        if df.at[i, "source"]:
            print(f"(context: {df.at[i, 'source']})")
        print("  ".join(f"{k} {v}" for k, v in KEYS.items()) + "  b back  q quit")
        ans = input("> ").strip().lower()
        if ans == "q":
            break
        if ans == "b":
            pos = max(pos - 1, 0)
            df.at[todo[pos], "label"] = ""
            continue
        if ans not in KEYS:
            print("?")
            continue
        df.at[i, "label"] = KEYS[ans]
        df.to_csv(path, index=False)
        pos += 1
    df.to_csv(path, index=False)
    counts = df["label"].value_counts()
    print("\nSaved. Counts:", ", ".join(f"{k} {v}" for k, v in counts.items() if k))


if __name__ == "__main__":
    main()
