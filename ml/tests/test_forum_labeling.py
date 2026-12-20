import importlib.util
from pathlib import Path

import pandas as pd


def _load(name):
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).resolve().parents[1] / "trigger_classifier" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


collect = _load("collect_forum_posts")
classify = _load("classify")


def test_excerpt_keeps_craving_sentence_with_context():
    text = ("Week two going okay. Then my boss yelled at me and the craving hit so hard. "
            "I went for a walk instead. Anyway, see you all tomorrow.")
    ex = collect.excerpt(text)
    assert "craving hit so hard" in ex and "Week two" in ex and "walk instead" in ex
    assert "tomorrow" not in ex


def test_excerpt_skips_posts_without_a_craving():
    assert collect.excerpt("Day 30 today, feeling amazing and proud of everyone here.") is None


def test_scrub_removes_handles_links_emails_numbers():
    s = collect.scrub("thanks u/someone_1 see https://x.com or mail a@b.com call 555-123-4567")
    assert "someone_1" not in s and "x.com" not in s and "a@b.com" not in s and "4567" not in s


def test_skipped_and_blank_rows_are_not_scored():
    labels = pd.DataFrame({"note_id": ["a", "b", "c"], "note": ["x", "y", "z"],
                           "label": ["stress", "skip", ""]})
    preds = pd.DataFrame({"note_id": ["a", "b", "c"], "pred": ["stress", "other", "other"]})
    assert "n = 1 notes" in classify.score(labels, preds)
