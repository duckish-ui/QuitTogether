import numpy as np
import pytest

tf = pytest.importorskip("tensorflow")

from qt_ml import FEATURE_NAMES  # noqa: E402
from qt_ml.export_tflite import build_tflite, tflite_predict  # noqa: E402


def test_tflite_matches_logistic_regression():
    rng = np.random.default_rng(1)
    coef, b = rng.normal(size=len(FEATURE_NAMES)), -1.3
    X = rng.uniform(-1, 1, (64, len(FEATURE_NAMES)))
    want = 1 / (1 + np.exp(-(X @ coef + b)))
    got = tflite_predict(build_tflite(coef.tolist(), b), X)
    assert np.max(np.abs(got - want)) < 1e-5
