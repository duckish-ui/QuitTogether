"""Export the trained logistic model to TFLite for the phone, and check it matches.

    python -m qt_ml.export_tflite --run runs/real-2027-01 --assets ../assets/ml

Logistic regression is just sigmoid(w·x + b), so it maps exactly onto one Keras
Dense(1, sigmoid) layer: we copy scikit-learn's weights in, convert, and then
assert the TFLite output matches scikit-learn to 1e-5 on random inputs.

Why the logistic model and not gradient boosting? Trees don't convert to
TFLite cleanly. If boosting ever beats logistic by a real margin on real data
(the bootstrap intervals in report.json will say), distill it into a small MLP
here instead.

Refuses to write into the app's assets from a synthetic run unless
--allow-synthetic is passed, so a fake model can't ship by accident.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from . import FEATURE_NAMES


def build_tflite(coef: list[float], intercept: float) -> bytes:
    import tensorflow as tf

    n = len(coef)
    inp = tf.keras.Input(shape=(n,), dtype=tf.float32, name="features")
    out = tf.keras.layers.Dense(1, activation="sigmoid", name="risk")(inp)
    model = tf.keras.Model(inp, out)
    model.layers[-1].set_weights([np.asarray(coef, np.float32).reshape(n, 1),
                                  np.asarray([intercept], np.float32)])
    return tf.lite.TFLiteConverter.from_keras_model(model).convert()


def tflite_predict(blob: bytes, X: np.ndarray) -> np.ndarray:
    import tensorflow as tf

    it = tf.lite.Interpreter(model_content=blob)
    it.allocate_tensors()
    i, o = it.get_input_details()[0], it.get_output_details()[0]
    out = []
    for row in X.astype(np.float32):
        it.set_tensor(i["index"], row[None, :])
        it.invoke()
        out.append(float(it.get_tensor(o["index"])[0, 0]))
    return np.array(out)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--assets", type=Path, required=True)
    p.add_argument("--allow-synthetic", action="store_true")
    a = p.parse_args()

    report = json.loads((a.run / "report.json").read_text(encoding="utf-8"))
    lr = report["logreg"]
    assert lr["feature_names"] == FEATURE_NAMES, "feature order changed since training"
    if report["synthetic"] and not a.allow_synthetic:
        raise SystemExit("Refusing to export a model trained on SYNTHETIC data. Pass --allow-synthetic "
                         "to write it somewhere for testing, never to ship.")

    blob = build_tflite(lr["coef"], lr["intercept"])
    X = np.random.default_rng(0).uniform(-1, 1, (256, len(FEATURE_NAMES)))
    expected = 1 / (1 + np.exp(-(X @ np.asarray(lr["coef"]) + lr["intercept"])))
    err = float(np.max(np.abs(tflite_predict(blob, X) - expected)))
    assert err < 1e-5, f"TFLite output differs from scikit-learn by {err}"

    a.assets.mkdir(parents=True, exist_ok=True)
    (a.assets / "risk_model.tflite").write_bytes(blob)
    meta = {
        "model_version": a.run.name,
        "threshold": lr["threshold"],
        "feature_names": FEATURE_NAMES,
        "trained_on": "SYNTHETIC (test only)" if report["synthetic"] else f"{report['n_users']} consented users",
        "test_roc_auc": report["results"]["logreg"]["roc_auc"],
        "baseline_roc_auc": report["results"]["baseline"]["roc_auc"],
    }
    (a.assets / "risk_model_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"wrote {len(blob)} byte model to {a.assets} (max |tflite - sklearn| = {err:.2e})")


if __name__ == "__main__":
    main()
