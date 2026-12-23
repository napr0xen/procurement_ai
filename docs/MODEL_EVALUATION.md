# Model evaluation

All data is **synthetic**, produced by `backend/ml/synth.py`, written by the same author as the parser.
Treat the perfect scores as a regression check, not as accuracy on real supplier documents.
Raw results: `backend/ml/results/`. Reproduce in `backend/`:

```bash
uv run python -m ml.eval_extraction
```

```bash
uv run python -m ml.eval_anomaly
```

## Extraction
| Set | Documents | Class accuracy | Field precision | Field recall | Line precision / recall | Seconds per document |
|---|---|---|---|---|---|---|
| PDF | 100 | 1.00 | 1.00 | 1.00 | 1.00 / 1.00 | 0.01 |
| XLSX | 100 | 1.00 | 1.00 | 1.00 | 1.00 / 1.00 | <0.01 |
| Scanned image | 40 | 1.00 | 1.00 | 1.00 | 1.00 / 1.00 | 0.96 |
| **Holdout: wording the rules never saw** | 50 | 1.00 | 1.00 | **0.50** | 1.00 / 1.00 | 0.01 |

On the holdout, reference, validity date, payment terms, delivery days and warranty were all missed
(recall 0.0). Missed fields appear as missing and can be typed in. The rules have not been tuned on the holdout.

An earlier XLSX run showed 0.90 recall because the generator expected a currency the file never stated;
the generator was corrected.

## Price anomaly detection
600 validation and 600 test cases, 15% anomalies. Thresholds chosen on validation.

| Method | Precision | Recall | F1 | False positive rate |
|---|---|---|---|---|
| Robust z (shipped threshold 3.5) | 0.977 | 0.988 | 0.982 | 0.004 |
| Local outlier factor | 0.921 | 0.965 | 0.943 | 0.014 |
| One-class SVM | 0.850 | 1.000 | 0.919 | 0.029 |
| Isolation forest | 0.660 | 0.824 | 0.733 | 0.070 |

## Not measured
Product-matching precision and recall on a labelled set (only the cases in `tests/test_logic.py`),
table-structure accuracy beyond line rows, ranking consistency, reconciliation accuracy beyond test cases,
character-level OCR accuracy, anything on real documents.
