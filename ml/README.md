# QuitTogether ML

Two measured ML features, plus a grounded QuitBot (see `quitbot/`):

1. **Relapse-risk model.** Predicts, at each check-in, whether the user will
   slip in the next 24 hours. Trained in Python, shipped to the phone as a
   TFLite model, used to time a nudge that opens QuitBot.
2. **Trigger classifier.** Gemini sorts free-text craving notes into six
   triggers (stress, social, alcohol, boredom, after meals, other), scored
   against hand labels with per-trigger F1.

The data contract both sides follow is in
[`docs/ml/DATA_CONTRACT.md`](../docs/ml/DATA_CONTRACT.md).

## Status: waiting on real data

The original app never stored check-ins, so there is nothing to train on
yet. The app now collects them, with opt-in consent. Every number this
pipeline produces today comes from **synthetic** data and only shows that the
code runs. None of it is a result. See
[`docs/FIREBASE_SETUP.md`](../docs/FIREBASE_SETUP.md) for the new Firebase
project and how much data to wait for.

## Setup

```powershell
cd ml
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pytest -q
```

## Pipeline

| Step | Command | Output |
|---|---|---|
| 0. Count and export (read-only, consented users, de-identified) | `python -m qt_ml.export_firestore --out data/export` | `data/export/{users,events}.csv` (git-ignored) |
| 1. Train and evaluate | `python -m qt_ml.train --data data/export --run runs/<name>` | `runs/<name>/report.{md,json}` |
| 2. Export to the app | `python -m qt_ml.export_tflite --run runs/<name> --assets ../assets/ml` | `assets/ml/risk_model.tflite` + `risk_model_meta.json` |
| Trigger test set (real text, before app data exists) | `python trigger_classifier/collect_forum_posts.py`, then `python trigger_classifier/label.py data/labels/forum_notes.csv` (see [labeling guide](trigger_classifier/LABELING_GUIDE.md)) | `data/labels/forum_notes.csv` (git-ignored) |
| Trigger F1 | `python trigger_classifier/classify.py predict --notes data/labels/forum_notes.csv --out runs/triggers/preds.csv`, then `score --labels data/labels/forum_notes.csv --preds runs/triggers/preds.csv` | `runs/triggers/trigger_eval.txt` |
| Pipeline smoke test | `python -m qt_ml.synthetic` then train on `data/synthetic` | stamped SYNTHETIC |

## Design choices (and why)

* **Time split, not a random split.** The model is used on future days, so it
  is tested on future days. Training rows whose 24-hour label window crosses
  the cutoff are dropped, so no training label sees the test period.
* **Baseline: "nudge every evening."** That's what a sensible app does without
  ML. The model has to beat it. "Precision at budget" compares the two with
  the same number of nudges: of the N windows each would nudge, how many came
  before a real slip?
* **Bootstrap by user.** With tens of users, one heavy logger can swing AUC, so
  confidence intervals resample whole users. If the AUC gain's interval
  includes 0, there's no claim to make.
* **Logistic regression ships, boosting is the check.** Logistic regression is
  `sigmoid(w·x + b)`, which maps exactly onto one TFLite dense layer, and the
  export asserts TFLite matches scikit-learn to 1e-5. Boosting shows whether
  non-linear structure is being left behind. If it wins clearly on real data,
  distill it into a small MLP.
* **Features are pre-scaled in the contract** (everything in [0, 1] or
  [−1, 1]), so the phone needs no scaler and Dart and Python can't drift on
  standardization constants.
* **Privacy.** Only `ml_consent == true` users are exported. Firebase ids are
  replaced with fresh random ids on every export, and notes, names and emails
  are dropped. Raw exports are git-ignored.
* **Synthetic data is a test fixture, not a dataset.** Its generator hard-codes
  the risk factors, so a model on it rediscovers them. `export_tflite` refuses
  to write a synthetic model into the app's assets.

## Resume numbers to fill in (from real runs only)

* Risk model: test ROC AUC vs. the evening baseline, with the 95% CI, and
  precision at the same nudge budget. From `runs/<name>/report.md`.
* Trigger classifier: macro F1 and per-trigger F1 on about 100 hand-labeled
  real notes. From `runs/triggers/trigger_eval.txt`.
* QuitBot: grounded vs. ungrounded pass rate on the eval suite. From
  `runs/quitbot/`.
