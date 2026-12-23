"""Compare price-anomaly detectors on labelled synthetic history.  python -m ml.eval_anomaly

Each case is one product's price history (normal) plus one new quote that may be anomalous.
Thresholds are chosen on the validation seed and reported once on the test seed.
"""

import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.svm import OneClassSVM

from app.anomaly import robust_z


def cases(seed: int, n: int = 600):
    rng = np.random.default_rng(seed)
    for _ in range(n):
        base = rng.uniform(20, 20000)
        sigma = rng.uniform(0.01, 0.08)  # normal market spread differs by product
        hist = base * np.exp(rng.normal(0, sigma, int(rng.integers(8, 60))))
        bad = rng.random() < 0.15
        if bad:  # over- or under-pricing of 25% to 3x
            value = base * (rng.uniform(1.25, 3.0) if rng.random() < 0.6 else rng.uniform(0.3, 0.75))
        else:
            value = base * np.exp(rng.normal(0, sigma))
        yield hist, float(value), bool(bad)


def scores(method: str, hist: np.ndarray, value: float) -> float:
    """Larger = more anomalous."""
    if method == "robust_z":
        return abs(robust_z(value, list(hist))[0])
    med = np.median(hist)
    X, v = (hist / med).reshape(-1, 1), np.array([[value / med]])
    if method == "isolation_forest":
        return float(-IsolationForest(n_estimators=100, random_state=0).fit(X).score_samples(v)[0])
    if method == "lof":
        return float(
            -LocalOutlierFactor(n_neighbors=min(10, len(X) - 1), novelty=True).fit(X).score_samples(v)[0]
        )
    return float(-OneClassSVM(nu=0.05, gamma="scale").fit(X).decision_function(v)[0])


def prf(pred, truth) -> dict:
    tp = int(np.sum(pred & truth))
    fp = int(np.sum(pred & ~truth))
    fn = int(np.sum(~pred & truth))
    p, r = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    return {
        "precision": round(p, 3),
        "recall": round(r, 3),
        "f1": round(2 * p * r / max(p + r, 1e-9), 3),
        "false_positive_rate": round(fp / max(int(np.sum(~truth)), 1), 3),
    }


def main() -> None:
    val, test = list(cases(1)), list(cases(2))
    results = {}
    for method in ("robust_z", "isolation_forest", "lof", "one_class_svm"):
        sv = np.array([scores(method, h, v) for h, v, _ in val])
        yv = np.array([b for *_, b in val])
        threshold = max(
            np.unique(np.quantile(sv, np.linspace(0.5, 0.99, 100))), key=lambda t: prf(sv > t, yv)["f1"]
        )
        st = np.array([scores(method, h, v) for h, v, _ in test])
        yt = np.array([b for *_, b in test])
        results[method] = {"threshold": round(float(threshold), 4), "test": prf(st > threshold, yt)}
        if method == "robust_z":
            results[method]["test_at_shipped_threshold_3.5"] = prf(st > 3.5, yt)
    out = {
        "validation_seed": 1,
        "test_seed": 2,
        "cases_per_split": 600,
        "anomaly_share": 0.15,
        "methods": results,
    }
    Path("ml/results").mkdir(exist_ok=True)
    Path("ml/results/anomaly.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
