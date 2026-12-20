"""Classify craving notes into the six triggers with Gemini, then score against hand labels.

Uses the same prompt the app uses (prompt.txt), so the eval measures what ships.

    set GEMINI_API_KEY=...
    python trigger_classifier/classify.py predict --notes data/labels/notes_labeled.csv --out runs/triggers/preds.csv
    python trigger_classifier/classify.py score --labels data/labels/notes_labeled.csv --preds runs/triggers/preds.csv

The labels CSV needs columns ``note_id, note, label`` (label = your hand label).
Label first, without looking at Gemini's answers, so they can't sway you.
How to get ~100 real notes: ``qt_ml.export_firestore --notes`` (consented users
only). Don't write notes yourself to pad the set; made-up notes are easier than
real ones and inflate F1.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import pandas as pd
from sklearn.metrics import classification_report, confusion_matrix, f1_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qt_ml import TRIGGERS  # noqa: E402

PROMPT = (Path(__file__).parent / "prompt.txt").read_text(encoding="utf-8")
MODEL = "gemini-3.5-flash-lite"  # same model as lib/ml/trigger_classifier.dart


def parse_label(text: str | None) -> str:
    """Same rule as lib/ml/trigger_classifier.dart: first valid label, else 'other'."""
    t = (text or "").strip().lower().replace(" ", "_").strip(".\"'`")
    return t if t in TRIGGERS else "other"


def predict(notes: pd.DataFrame) -> pd.DataFrame:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    cfg = types.GenerateContentConfig(temperature=0)  # no output cap: thinking tokens count against it
    out = []
    for r in notes.itertuples():
        for attempt in range(4):
            try:
                resp = client.models.generate_content(model=MODEL, contents=PROMPT + r.note, config=cfg)
                out.append({"note_id": r.note_id, "raw": resp.text, "pred": parse_label(resp.text)})
                break
            except Exception as e:  # rate limits: back off and retry
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt)
                print(f"retry {r.note_id}: {e}", file=sys.stderr)
    return pd.DataFrame(out)


def labeled_only(df: pd.DataFrame) -> pd.DataFrame:
    """Rows with a real trigger label (drops blanks and label.py's 'skip')."""
    return df[df["label"].isin(TRIGGERS)] if "label" in df else df


def score(labels: pd.DataFrame, preds: pd.DataFrame) -> str:
    df = labeled_only(labels).merge(preds, on="note_id")
    y, p = df["label"], df["pred"]
    lines = [
        f"n = {len(df)} notes, model {MODEL}",
        f"macro F1 = {f1_score(y, p, labels=TRIGGERS, average='macro', zero_division=0):.3f}",
        "",
        classification_report(y, p, labels=TRIGGERS, zero_division=0, digits=3),
        "Confusion matrix (rows = your label, columns = Gemini):",
        pd.DataFrame(confusion_matrix(y, p, labels=TRIGGERS), index=TRIGGERS, columns=TRIGGERS).to_string(),
    ]
    if len(df) < 100:
        lines.append(f"\nOnly {len(df)} notes: per-trigger F1 on a handful of examples is noisy.")
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("predict")
    a1.add_argument("--notes", type=Path, required=True)
    a1.add_argument("--out", type=Path, required=True)
    a2 = sub.add_parser("score")
    a2.add_argument("--labels", type=Path, required=True)
    a2.add_argument("--preds", type=Path, required=True)
    a = p.parse_args()
    if a.cmd == "predict":
        preds = predict(labeled_only(pd.read_csv(a.notes)))
        a.out.parent.mkdir(parents=True, exist_ok=True)
        preds.to_csv(a.out, index=False)
        print(f"wrote {len(preds)} predictions -> {a.out}")
    else:
        report = score(pd.read_csv(a.labels), pd.read_csv(a.preds))
        print(report)
        (a.preds.parent / "trigger_eval.txt").write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
