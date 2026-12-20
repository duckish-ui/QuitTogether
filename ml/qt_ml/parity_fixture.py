"""Write a fixture that pins Python and Dart feature code to the same numbers.

    python -m qt_ml.parity_fixture   # writes ../test/ml/fixtures/risk_features_parity.json

``test/ml/risk_features_parity_test.dart`` loads the same events, runs
``computeRiskFeatures`` on each, and fails if any feature differs from the
Python value by more than 1e-6. If someone changes a feature on one side
only, CI catches it before the phone scores with features the model never saw.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from . import FEATURE_NAMES
from .synthetic import generate
from .features import build_rows

OUT = Path(__file__).resolve().parents[2] / "test" / "ml" / "fixtures" / "risk_features_parity.json"


def main() -> None:
    users, events = generate(n_users=4, days=20, seed=11)
    events["created_at"] = events["created_at"].dt.floor("s")  # Dart DateTime has no nanoseconds
    rows = build_rows(users, events)
    events = events.sort_values("created_at", ignore_index=True)
    cases = []
    for uid, g in events.groupby("user_id"):
        q = users.set_index("user_id").loc[uid, "quit_date"]
        r = rows[rows.user_id == uid].reset_index(drop=True)
        cases.append({
            "user_id": uid,
            "quit_date_utc": pd.Timestamp(q).isoformat() + "Z",
            "events": [{
                "created_at_utc": pd.Timestamp(e.created_at).isoformat() + "Z",
                "type": e.type, "intensity": int(e.intensity), "mood": int(e.mood),
                "trigger": e.trigger if isinstance(e.trigger, str) else "",
                "tz_offset_min": int(e.tz_offset_min),
            } for e in g.itertuples()],
            "expected": [{"t_utc": pd.Timestamp(x.t).isoformat() + "Z",
                          "features": [float(getattr(x, f)) for f in FEATURE_NAMES]}
                         for x in r.itertuples()],
        })
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"feature_names": FEATURE_NAMES, "cases": cases}, indent=1), encoding="utf-8")
    print(f"wrote {sum(len(c['expected']) for c in cases)} expected rows -> {OUT}")


if __name__ == "__main__":
    main()
