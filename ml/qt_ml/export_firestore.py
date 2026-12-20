"""Step 0: count what's in Firestore, then export consented check-ins de-identified.

Read-only against Firestore. Needs a service-account key for the project:

    set GOOGLE_APPLICATION_CREDENTIALS=C:\\path\\to\\service-account.json
    python -m qt_ml.export_firestore --count-only
    python -m qt_ml.export_firestore --out data/export

The export writes two CSVs that ``qt_ml.features`` reads:

* ``users.csv``  -> user_id (random), quit_date
* ``events.csv`` -> user_id, created_at (UTC), tz_offset_min, type, intensity,
  mood, trigger, trigger_source

Never exported: Firebase uid, email, names, phone, photo, notes. Notes for
trigger-label work are written separately (``--notes``) and stay local.
"""

from __future__ import annotations

import argparse
import secrets
from collections import Counter
from pathlib import Path

import pandas as pd


def _client():
    import firebase_admin
    from firebase_admin import firestore

    if not firebase_admin._apps:
        firebase_admin.initialize_app()
    return firestore.client()


def count(db) -> dict:
    """Print and return counts of every top-level collection and of check-ins."""
    out: dict = {}
    for col in db.collections():
        out[col.id] = sum(1 for _ in col.list_documents())
    users = list(db.collection("users").stream())
    consented = [u for u in users if (u.to_dict() or {}).get("ml_consent") is True]
    types: Counter = Counter()
    per_user = []
    with_notes = 0
    for u in users:
        n = 0
        for c in u.reference.collection("check_ins").stream():
            d = c.to_dict() or {}
            types[d.get("type", "?")] += 1
            with_notes += bool((d.get("note") or "").strip())
            n += 1
        per_user.append(n)
    out["users_total"] = len(users)
    out["users_ml_consent"] = len(consented)
    out["check_ins_by_type"] = dict(types)
    out["check_ins_with_note"] = with_notes
    out["users_with_10plus_check_ins"] = sum(n >= 10 for n in per_user)
    for k, v in out.items():
        print(f"{k:32s} {v}")
    return out


def export(db, out_dir: Path, notes_path: Path | None) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    users_rows, event_rows, note_rows = [], [], []
    for u in db.collection("users").stream():
        ud = u.to_dict() or {}
        if ud.get("ml_consent") is not True:
            continue
        rid = secrets.token_hex(6)  # new random id every export; no mapping kept
        users_rows.append({"user_id": rid, "quit_date": ud.get("quit_date")})
        for c in u.reference.collection("check_ins").stream():
            d = c.to_dict() or {}
            event_rows.append(
                {
                    "user_id": rid,
                    "created_at": d.get("created_at"),
                    "tz_offset_min": d.get("tz_offset_min", 0),
                    "type": d.get("type"),
                    "intensity": d.get("intensity", 0),
                    "mood": d.get("mood", 3),
                    "trigger": d.get("trigger", ""),
                    "trigger_source": d.get("trigger_source", ""),
                }
            )
            note = (d.get("note") or "").strip()
            if notes_path and note:
                note_rows.append({"note_id": secrets.token_hex(6), "note": note,
                                  "user_trigger": d.get("trigger", "")})
    pd.DataFrame(users_rows).to_csv(out_dir / "users.csv", index=False)
    pd.DataFrame(event_rows).to_csv(out_dir / "events.csv", index=False)
    print(f"exported {len(users_rows)} consented users, {len(event_rows)} events -> {out_dir}")
    if notes_path:
        notes_path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(note_rows).to_csv(notes_path, index=False)
        print(f"wrote {len(note_rows)} notes for labeling -> {notes_path} (do not commit)")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--count-only", action="store_true")
    p.add_argument("--out", type=Path, default=Path("data/export"))
    p.add_argument("--notes", type=Path, default=None,
                   help="also write consented notes for hand labeling, e.g. data/labels/notes_to_label.csv")
    a = p.parse_args()
    db = _client()
    count(db)
    if not a.count_only:
        export(db, a.out, a.notes)


if __name__ == "__main__":
    main()
