"""QuitTogether ML pipeline: Firestore export, features, training, evaluation, TFLite export."""

TRIGGERS = ["stress", "social", "alcohol", "boredom", "after_meals", "other"]

# Must match docs/ml/DATA_CONTRACT.md and lib/ml/risk_features.dart, in order.
FEATURE_NAMES = [
    "hour_sin",
    "hour_cos",
    "is_weekend",
    "streak_days",
    "cravings_24h",
    "intensity",
    "hours_since_last_craving",
    "mood",
] + [f"trig_{t}" for t in TRIGGERS]
