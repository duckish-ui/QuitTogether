"""Train and evaluate the relapse-risk model on a time split.

    python -m qt_ml.train --data data/export --run runs/real-2027-01
    python -m qt_ml.train --data data/synthetic --run runs/synthetic   # pipeline test

What it does:

1. Builds feature rows (``qt_ml.features``).
2. Splits by time: the earliest 75% of the timeline trains, the rest tests.
   Training rows whose 24 h label window reaches past the cutoff are dropped
   ("purged"), so no training label peeks into the test period.
3. Compares three scorers on the same test rows:
   * baseline: "nudge every evening" (local hour 18-22 scores 1, else 0)
   * logistic regression (C picked by user-grouped CV on the train part)
   * gradient boosting (HistGradientBoosting)
4. Reports ROC AUC, PR AUC, and precision at the baseline's nudge budget
   (if the baseline sends N nudges, how many of the model's top N land before
   a real slip?), with 95% bootstrap intervals resampled by user.
5. Saves the logistic model's weights for ``qt_ml.export_tflite``.
"""

from __future__ import annotations

import os

os.environ.setdefault("LOKY_MAX_CPU_COUNT", str(os.cpu_count() or 1))  # silences a joblib core-count warning on Windows

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GroupKFold

from . import FEATURE_NAMES
from .features import LABEL_HORIZON_H, build_rows, load

TRAIN_FRAC = 0.75


def time_split(rows: pd.DataFrame, frac: float = TRAIN_FRAC):
    cutoff = rows["t"].quantile(frac)
    train = rows[rows["t"] + pd.Timedelta(hours=LABEL_HORIZON_H) <= cutoff]
    test = rows[rows["t"] > cutoff]
    return train, test, cutoff


def evening_baseline(df: pd.DataFrame) -> np.ndarray:
    return ((df["local_hour"] >= 18) & (df["local_hour"] < 23)).astype(float).to_numpy()


def precision_at_budget(y: np.ndarray, score: np.ndarray, budget: int) -> float:
    if budget <= 0:
        return float("nan")
    order = np.argsort(-score, kind="stable")[:budget]
    return float(y[order].mean())


def metrics(y, score, budget) -> dict:
    return {
        "roc_auc": float(roc_auc_score(y, score)),
        "pr_auc": float(average_precision_score(y, score)),
        "precision_at_budget": precision_at_budget(y, score, budget),
    }


def bootstrap_ci(test: pd.DataFrame, scores: dict[str, np.ndarray], budget_frac: float,
                 n: int = 500, seed: int = 0) -> dict:
    """95% intervals, resampling whole users so one heavy user can't dominate."""
    rng = np.random.default_rng(seed)
    users = test["user_id"].unique()
    idx_by_user = test.groupby("user_id").indices
    y_all = test["label"].to_numpy()
    acc: dict[str, list] = {k: [] for k in scores}
    acc["auc_gain_gbm_vs_baseline"] = []
    acc["auc_gain_lr_vs_baseline"] = []
    for _ in range(n):
        pick = np.concatenate([idx_by_user[u] for u in rng.choice(users, len(users))])
        y = y_all[pick]
        if y.min() == y.max():
            continue
        b = max(int(round(budget_frac * len(pick))), 1)
        m = {k: metrics(y, s[pick], b) for k, s in scores.items()}
        for k in scores:
            acc[k].append(m[k]["roc_auc"])
        acc["auc_gain_gbm_vs_baseline"].append(m["gbm"]["roc_auc"] - m["baseline"]["roc_auc"])
        acc["auc_gain_lr_vs_baseline"].append(m["logreg"]["roc_auc"] - m["baseline"]["roc_auc"])
    return {k: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))] for k, v in acc.items()}


def fit_logreg(X, y, groups) -> tuple[LogisticRegression, float]:
    best_c, best = 1.0, -1.0
    n_splits = min(5, len(np.unique(groups)))
    for c in [0.01, 0.1, 1.0, 10.0]:
        aucs = []
        for tr, va in GroupKFold(n_splits).split(X, y, groups):
            if y[va].min() == y[va].max():
                continue
            m = LogisticRegression(C=c, max_iter=2000).fit(X[tr], y[tr])
            aucs.append(roc_auc_score(y[va], m.predict_proba(X[va])[:, 1]))
        if aucs and np.mean(aucs) > best:
            best_c, best = c, float(np.mean(aucs))
    return LogisticRegression(C=best_c, max_iter=2000).fit(X, y), best_c


def run(data_dir: Path, run_dir: Path) -> dict:
    synthetic = (data_dir / "SYNTHETIC").exists()
    users, events = load(data_dir)
    rows = build_rows(users, events)
    train, test, cutoff = time_split(rows)
    Xtr, ytr = train[FEATURE_NAMES].to_numpy(np.float32), train["label"].to_numpy()
    Xte, yte = test[FEATURE_NAMES].to_numpy(np.float32), test["label"].to_numpy()

    lr, c = fit_logreg(Xtr, ytr, train["user_id"].to_numpy())
    gbm = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_leaf_nodes=15,
                                         l2_regularization=1.0, random_state=0).fit(Xtr, ytr)

    base = evening_baseline(test)
    budget = int(base.sum())
    scores = {"baseline": base, "logreg": lr.predict_proba(Xte)[:, 1], "gbm": gbm.predict_proba(Xte)[:, 1]}
    results = {k: metrics(yte, s, budget) for k, s in scores.items()}
    ci = bootstrap_ci(test, scores, budget_frac=budget / len(test))

    # Phone threshold: nudge about as often as the evening rule did on training data.
    tr_rate = evening_baseline(train).mean()
    threshold = float(np.quantile(lr.predict_proba(Xtr)[:, 1], 1 - tr_rate))

    report = {
        "data": str(data_dir),
        "synthetic": synthetic,
        "warning": "SYNTHETIC DATA: pipeline test only, not a result." if synthetic else None,
        "n_users": int(rows["user_id"].nunique()),
        "n_rows": {"train": int(len(train)), "test": int(len(test)), "purged": int(len(rows) - len(train) - len(test))},
        "positive_rate": {"train": float(ytr.mean()), "test": float(yte.mean())},
        "cutoff_utc": str(cutoff),
        "nudge_budget": budget,
        "results": results,
        "roc_auc_95ci": ci,
        "logreg": {"C": c, "coef": lr.coef_[0].tolist(), "intercept": float(lr.intercept_[0]),
                   "feature_names": FEATURE_NAMES, "threshold": threshold},
    }
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (run_dir / "report.md").write_text(to_markdown(report), encoding="utf-8")
    print(to_markdown(report))
    return report


def to_markdown(r: dict) -> str:
    lines = []
    if r["synthetic"]:
        lines += ["> **SYNTHETIC DATA. These numbers test the code, not the idea. Do not report them.**", ""]
    lines += [
        f"Users: {r['n_users']} · train rows {r['n_rows']['train']} · test rows {r['n_rows']['test']} "
        f"· purged {r['n_rows']['purged']} · test slip rate {r['positive_rate']['test']:.1%}",
        f"Nudge budget (evening rule on test): {r['nudge_budget']}",
        "",
        "| Scorer | ROC AUC (95% CI) | PR AUC | Precision at budget |",
        "|---|---|---|---|",
    ]
    for k in ["baseline", "logreg", "gbm"]:
        m, ci = r["results"][k], r["roc_auc_95ci"][k]
        lines.append(f"| {k} | {m['roc_auc']:.3f} ({ci[0]:.3f}–{ci[1]:.3f}) | {m['pr_auc']:.3f} "
                     f"| {m['precision_at_budget']:.3f} |")
    g = r["roc_auc_95ci"]
    lines += ["", f"AUC gain vs baseline, 95% CI: logreg {g['auc_gain_lr_vs_baseline'][0]:+.3f} to "
                  f"{g['auc_gain_lr_vs_baseline'][1]:+.3f}; gbm {g['auc_gain_gbm_vs_baseline'][0]:+.3f} to "
                  f"{g['auc_gain_gbm_vs_baseline'][1]:+.3f}", ""]
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--run", type=Path, required=True)
    a = p.parse_args()
    run(a.data, a.run)


if __name__ == "__main__":
    main()
