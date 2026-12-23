# ML research and choices

Full survey: [research/TECHNICAL_EVALUATION.md](research/TECHNICAL_EVALUATION.md). That survey recommends
more than was built; this page records what the code actually does.

| Task | Built | Considered, not built | Why |
|---|---|---|---|
| Text from PDFs | pdfplumber word positions | – | exact for digital PDFs |
| OCR | RapidOCR (PP-OCR models, ONNX) | PaddleOCR runtime, PP-Structure | size; PP-Structure left for a later Linux spike |
| Document class and fields | rules | layout-aware transformers | no labelled data; traceability |
| Product matching | attributes (brand, family, model, RAM, storage, CPU, OS) + rapidfuzz | sentence embeddings | **not built**: items with no shared wording or model code are left for a person |
| Price anomalies | robust z-score (median, MAD) | Isolation Forest, LOF, One-Class SVM | compared in `ml/eval_anomaly.py` |
| Autoencoder | no | – | a single price feature and little history do not justify it |
| XGBoost, SHAP | no | – | no labels; the z-score is already fully explainable |
| Assistant | intent matching, database queries | LLM with retrieval | no figure can be invented; no document text reaches a model |
| Arabic | Arabic-Indic digits, a few keywords | Arabic OCR model | **not configured or tested** |
