# ML data contract

This file is the single source of truth shared by the Flutter app (which collects
data and runs the model on the phone) and the Python pipeline in `ml/` (which
trains it). If you change a field or a feature here, change both sides.

## Step 0 finding (Dec 2026)

The live app does **not** record check-ins, cravings, moods, triggers or slips.
Its Firestore collections are `users`, `appointments`, `transactions`,
`transactionCategories`, `budgets`, `userList` and `budgetList`, all inherited
from the FlutterFlow template. QuitBot chats are sent to Gemini and are not
stored. So there is no real data to train on yet, and the first job is to
collect it, with consent.

## Firestore schema (new)

### `users/{uid}` (new fields)

| Field | Type | Meaning |
|---|---|---|
| `ml_consent` | bool | User opted in to their de-identified check-ins being used to improve the model. Default false. |
| `ml_consent_at` | timestamp | When they opted in (or out). |
| `quit_date` | timestamp | The day they quit. Used for the streak when they have no slip yet. |

### `users/{uid}/check_ins/{id}` (new subcollection)

| Field | Type | Meaning |
|---|---|---|
| `created_at` | timestamp | When the event happened (device time, stored as UTC). |
| `type` | string | `craving`, `slip` (smoked/vaped) or `daily` (a check-in with no craving). |
| `intensity` | int 1–10 | Craving strength. 0 for `daily`. |
| `mood` | int 1–5 | 1 = very low, 5 = very good. |
| `trigger` | string | One of `stress`, `social`, `alcohol`, `boredom`, `after_meals`, `other`, or empty. |
| `trigger_source` | string | `user` (picked a chip), `gemini` (classified from the note) or empty. |
| `note` | string | Optional free text. Never leaves the user's own document unless `ml_consent` is true. |
| `tz_offset_min` | int | Device UTC offset in minutes, so hour of day can be computed in local time. |

Rules: a user can only read and write their own `check_ins`.

## Prediction unit and label

* **Unit:** one check-in event (`craving` or `daily`) by one user at time *t*.
* **Label:** 1 if the same user logs a `slip` in the 24 hours after *t*, else 0.
* Slip events themselves are not prediction rows (they are outcomes).

## Features (computed at time *t* from that user's own history only)

Order matters: this is the input vector order for the TFLite model.

| # | Name | Definition |
|---|---|---|
| 0 | `hour_sin` | sin(2π · local_hour / 24) |
| 1 | `hour_cos` | cos(2π · local_hour / 24) |
| 2 | `is_weekend` | 1 if local day is Sat or Sun |
| 3 | `streak_days` | days since last slip (or since `quit_date`), capped at 90, divided by 90 |
| 4 | `cravings_24h` | number of `craving` events in the 24 h before *t* (excluding this one), capped at 10, divided by 10 |
| 5 | `intensity` | this event's intensity / 10 |
| 6 | `hours_since_last_craving` | hours since the previous `craving`, capped at 72, divided by 72 (1.0 if none) |
| 7 | `mood` | (mood − 1) / 4 |
| 8–13 | `trig_stress`, `trig_social`, `trig_alcohol`, `trig_boredom`, `trig_after_meals`, `trig_other` | one-hot of this event's trigger (all 0 if empty) |

All features are scaled to roughly [0, 1] (or [−1, 1] for the hour terms) on
both sides, so the phone does no extra standardization: the exported model
takes the raw 14-float vector above.

## On-device nudge policy

* Score each new check-in, and once at app open using a synthetic `daily` event
  for "now".
* If risk ≥ the threshold shipped in `assets/ml/risk_model_meta.json` and the
  user was not nudged in the last 6 hours, show the nudge card that opens QuitBot.

## Privacy

* Training export only includes users with `ml_consent == true`.
* The export drops `uid`, email, names and notes; users are re-keyed to random
  ids and timestamps are kept only as local hour, weekday and relative order.
* Notes are only sent to Gemini for trigger classification when the user has
  typed one and has consented.
* Synthetic data in `ml/data/synthetic/` is for testing the pipeline only. Its
  metrics are never reported as results.
