"""Python half of the Dart/Python feature parity check (Dart half: test/ml/)."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from qt_ml import FEATURE_NAMES
from qt_ml.features import build_rows

FIXTURE = Path(__file__).resolve().parents[2] / "test" / "ml" / "fixtures" / "risk_features_parity.json"


def test_features_py_still_matches_fixture():
    d = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert d["feature_names"] == FEATURE_NAMES
    for c in d["cases"]:
        users = pd.DataFrame([{"user_id": c["user_id"], "quit_date": pd.Timestamp(c["quit_date_utc"])}])
        events = pd.DataFrame([{**e, "user_id": c["user_id"], "created_at": pd.Timestamp(e["created_at_utc"])}
                               for e in c["events"]])
        rows = build_rows(users, events)
        got = rows[FEATURE_NAMES].to_numpy()
        want = np.array([x["features"] for x in c["expected"]])
        np.testing.assert_allclose(got, want, atol=1e-9)
