import numpy as np
import pandas as pd
import pytest

from qt_ml import FEATURE_NAMES
from qt_ml.features import build_rows
from qt_ml.train import time_split


def ev(uid, ts, typ, intensity=5, mood=3, trigger="stress", tz=0):
    return {"user_id": uid, "created_at": pd.Timestamp(ts), "tz_offset_min": tz, "type": typ,
            "intensity": intensity, "mood": mood, "trigger": trigger, "trigger_source": "user"}


@pytest.fixture
def rows():
    users = pd.DataFrame([{"user_id": "a", "quit_date": pd.Timestamp("2026-01-01")}])
    events = pd.DataFrame([
        ev("a", "2026-01-03 08:00", "craving"),
        ev("a", "2026-01-03 20:00", "craving", intensity=9, trigger="alcohol"),
        ev("a", "2026-01-04 02:00", "slip", trigger=""),
        ev("a", "2026-01-06 12:00", "daily", intensity=0, trigger=""),
    ])
    return build_rows(users, events)


def test_one_row_per_non_slip_event(rows):
    assert len(rows) == 3
    assert list(rows.columns[3:-1]) == FEATURE_NAMES


def test_label_looks_24h_ahead_only(rows):
    # 08:00 and 20:00 cravings are both within 24 h of the 02:00 slip; the later daily is not.
    assert rows["label"].tolist() == [1, 1, 0]


def test_history_features_use_the_past_only(rows):
    r = rows.iloc[1]
    assert r["cravings_24h"] == pytest.approx(0.1)           # one earlier craving, this one excluded
    assert r["hours_since_last_craving"] == pytest.approx(12 / 72)
    assert r["intensity"] == pytest.approx(0.9)
    assert r["trig_alcohol"] == 1 and r["trig_stress"] == 0
    assert r["streak_days"] == pytest.approx((2 + 20 / 24) / 90)  # since quit date, slip is in the future
    d = rows.iloc[2]
    assert d["streak_days"] == pytest.approx((2 + 10 / 24) / 90)  # since the slip
    assert d["hours_since_last_craving"] == pytest.approx(64 / 72)  # Jan 3 20:00 -> Jan 6 12:00


def test_local_hour_uses_timezone():
    users = pd.DataFrame([{"user_id": "b", "quit_date": pd.Timestamp("2026-01-01")}])
    events = pd.DataFrame([ev("b", "2026-01-03 03:00", "craving", tz=-480)])  # 03:00 UTC = 19:00 PST
    r = build_rows(users, events).iloc[0]
    assert r["local_hour"] == 19
    assert r["hour_sin"] == pytest.approx(np.sin(2 * np.pi * 19 / 24))


def test_time_split_purges_rows_whose_label_crosses_cutoff():
    t = pd.date_range("2026-01-01", periods=100, freq="6h")
    rows = pd.DataFrame({"t": t, "user_id": "x", "label": 0})
    train, test, cutoff = time_split(rows)
    assert (train["t"] + pd.Timedelta(hours=24) <= cutoff).all()
    assert (test["t"] > cutoff).all()
    assert len(train) + len(test) < len(rows)


def test_no_previous_craving_means_one():
    users = pd.DataFrame([{"user_id": "c", "quit_date": pd.Timestamp("2026-01-01")}])
    r = build_rows(users, pd.DataFrame([ev("c", "2026-01-02 10:00", "craving")])).iloc[0]
    assert r["hours_since_last_craving"] == 1.0
