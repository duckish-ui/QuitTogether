"""Turn raw check-in events into model rows, exactly as docs/ml/DATA_CONTRACT.md says.

Every feature for an event at time t uses only that user's events strictly
before t (plus the event itself), so nothing leaks from the future. The label
is the only thing that looks ahead: did the user log a slip in (t, t + 24h]?
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import FEATURE_NAMES, TRIGGERS

H = np.timedelta64(1, "h")
LABEL_HORIZON_H = 24


def load(data_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    users = pd.read_csv(data_dir / "users.csv", parse_dates=["quit_date"])
    events = pd.read_csv(data_dir / "events.csv", parse_dates=["created_at"])
    return users, events


def _to_utc_naive(s: pd.Series) -> pd.Series:
    s = pd.to_datetime(s, utc=True)
    return s.dt.tz_convert(None)


def build_rows(users: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """One row per craving/daily event: user_id, t, the 14 features, label."""
    ev = events.copy()
    ev["created_at"] = _to_utc_naive(ev["created_at"])
    ev["trigger"] = ev["trigger"].fillna("").astype(str)
    ev["tz_offset_min"] = ev["tz_offset_min"].fillna(0).astype(int)
    quit = users.set_index("user_id")["quit_date"]
    quit = _to_utc_naive(quit) if len(quit) else quit

    out = []
    for uid, g in ev.sort_values("created_at").groupby("user_id", sort=False):
        t = g["created_at"].to_numpy("datetime64[ns]")
        typ = g["type"].to_numpy()
        slip_t = t[typ == "slip"]
        crav_t = t[typ == "craving"]
        q = quit.get(uid, pd.NaT)
        q = np.datetime64(q) if pd.notna(q) else (t[0] if len(t) else None)

        for i in np.flatnonzero(typ != "slip"):
            ti = t[i]
            row = g.iloc[i]
            local = pd.Timestamp(ti) + pd.Timedelta(minutes=int(row["tz_offset_min"]))
            hour = local.hour + local.minute / 60

            k = np.searchsorted(slip_t, ti, side="left")  # slips strictly before ti
            since = ti - slip_t[k - 1] if k > 0 else ti - q
            streak = max(since / np.timedelta64(1, "D"), 0.0)

            lo = np.searchsorted(crav_t, ti - 24 * H, side="right")
            hi = np.searchsorted(crav_t, ti, side="left")  # excludes this event
            n24 = hi - lo
            last_c = (ti - crav_t[hi - 1]) / H if hi > 0 else None

            future = slip_t[k:]
            label = int(np.any((future > ti) & (future <= ti + LABEL_HORIZON_H * H)))

            trig = row["trigger"]
            feats = [
                np.sin(2 * np.pi * hour / 24),
                np.cos(2 * np.pi * hour / 24),
                float(local.dayofweek >= 5),
                min(streak, 90) / 90,
                min(n24, 10) / 10,
                float(row["intensity"] or 0) / 10,
                1.0 if last_c is None else min(last_c, 72) / 72,
                (float(row["mood"] if pd.notna(row["mood"]) else 3) - 1) / 4,
            ] + [float(trig == x) for x in TRIGGERS]
            out.append([uid, pd.Timestamp(ti), int(hour), *feats, label])

    cols = ["user_id", "t", "local_hour", *FEATURE_NAMES, "label"]
    return pd.DataFrame(out, columns=cols)
