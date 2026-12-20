import importlib.util
from pathlib import Path

import pandas as pd

spec = importlib.util.spec_from_file_location(
    "classify", Path(__file__).resolve().parents[1] / "trigger_classifier" / "classify.py")
classify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(classify)


def test_parse_label_normalizes_and_falls_back():
    assert classify.parse_label("Stress") == "stress"
    assert classify.parse_label(" after meals.\n") == "after_meals"
    assert classify.parse_label("I think it's alcohol") == "other"
    assert classify.parse_label(None) == "other"


def test_prompt_lists_every_trigger():
    for t in classify.TRIGGERS:
        assert f"{t}:" in classify.PROMPT


def test_score_reports_macro_f1():
    labels = pd.DataFrame({"note_id": [1, 2, 3, 4], "note": list("abcd"),
                           "label": ["stress", "social", "alcohol", "boredom"]})
    preds = pd.DataFrame({"note_id": [1, 2, 3, 4], "pred": ["stress", "social", "alcohol", "other"]})
    out = classify.score(labels, preds)
    assert "macro F1" in out and "n = 4" in out
