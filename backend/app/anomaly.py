"""Price outlier detection. Robust z-score: chosen over the ML candidates in ml/eval_anomaly.py."""

import statistics

MIN_HISTORY = 5
THRESHOLD = 3.5
# Floor on the spread, so a near-constant history does not turn a 1% change into an outlier.
MIN_SPREAD = 0.02


def robust_z(value: float, history: list[float]) -> tuple[float, float] | None:
    """(z, median) or None when there is too little history to say anything."""
    if len(history) < MIN_HISTORY:
        return None
    med = statistics.median(history)
    if med <= 0:
        return None
    mad = statistics.median(abs(h - med) for h in history)
    spread = max(1.4826 * mad, MIN_SPREAD * med)
    return (value - med) / spread, med
