# ProcureVision AI: technical evaluation

Date: 2026-12-23. Target: Python 3.12, FastAPI, CPU only, macOS arm64 and Linux Docker.

**How to read this.** A link means the page was returned by a web search or fetch during this research. Many links were seen only as search results or search summaries, so confirm licence and API details on the page before release. **[UNVERIFIED]** means no source was seen. Ratings and recommendations are engineering judgement. Nothing was installed, run or benchmarked.

## 1. Layout, OCR and table extraction

| Option | Strengths | Weaknesses here | Licence |
|---|---|---|---|
| [pdfplumber](https://github.com/jsvine/pdfplumber) | Reads text and ruled or text-aligned tables straight from the PDF | No OCR; "works best on machine-generated" PDFs; Arabic not documented | MIT |
| [PaddleOCR + PP-StructureV3](https://paddlepaddle.github.io/PaddleOCR/main/en/version3.x/pipeline_usage/PP-StructureV3.html) | Layout, OCR and table recognition in one pipeline | Heavy; [reported failure on an M4 Mac](https://github.com/PaddlePaddle/PaddleOCR/discussions/15277) (resolution not checked) | Apache-2.0 toolkit ([report](https://arxiv.org/html/2507.05595v1)) |
| [RapidOCR](https://github.com/RapidAI/RapidOCR) (ONNX) + [RapidTable](https://github.com/RapidAI/RapidTable) | PP-OCR models on ONNX Runtime; [Arabic recogniser listed](https://rapidai.github.io/RapidOCRDocs/main/model_list/) | Separate table and layout pieces to wire up | Apache-2.0 code; model weights derive from PaddleOCR |
| [Tesseract](https://huggingface.co/lm-kit/tessdata-best/blob/main/ara.traineddata) | Small, mature, has `ara` data | No table structure **[UNVERIFIED]**; weak on noisy photos **[UNVERIFIED]** | tessdata_best: Apache-2.0 |
| [docTR](https://github.com/mindee/doctr) | Clean detection and recognition API | Arabic relies on [vocabulary](https://github.com/mindee/doctr/issues/490) plus a [community checkpoint](https://huggingface.co/madskills/doctr-parseq-arabic) (licence unchecked) | Apache-2.0 |
| Multimodal LLM | Flexible on unseen layouts; strong on Arabic in [KITAB-Bench](https://arxiv.org/abs/2502.14949v1) | Can output plausible wrong values **[UNVERIFIED: no study retrieved]**; cost, data leaves the host, or needs a GPU to self-host | per vendor |

PaddlePaddle on macOS is [Apple Silicon and CPU only, and lists Python 3.12](https://www.paddlepaddle.org.cn/documentation/docs/en/install/pip/macos-pip_en.html). So PaddleOCR is possible on the target, but not proven here.

**Recommendation.**
1. Born-digital PDF (has a usable text layer): pdfplumber. No OCR.
2. Scans and images: RapidOCR + RapidTable on ONNX Runtime, the same stack on both platforms.
3. Keep PP-StructureV3 as a Linux-only upgrade if tables from step 2 fail on our own sample set.
4. No LLM in the default path. If added later, use it only as an opt-in fallback, and check every number against the OCR text and the arithmetic (quantity x price = line total).

Route per page, because one PDF can mix text and scanned pages. Store a bounding box and confidence for every extracted field.

## 2. Arabic OCR

| Option | Note |
|---|---|
| `arabic_PP-OCRv5` mobile via RapidOCR | [Listed for ONNX Runtime](https://rapidai.github.io/RapidOCRDocs/main/model_list/); needs the RTL extra dependencies. No PP-OCRv6 Arabic model listed there |
| PaddleOCR Arabic | [Same model family](https://www.paddleocr.ai/v3.6.0/en/version3.x/algorithm/PP-OCRv5/PP-OCRv5_multi_languages.html); heavier runtime |
| Tesseract `ara` / `Arabic` script | [Try both](https://groups.google.com/g/tesseract-ocr/c/aquIaYX-dZk); a [user report](https://groups.google.com/g/tesseract-ocr/c/7GRGV9NjFow/m/BcCWt56KBQAJ) says Arabic-Indic digits come out as Western digits |
| Vision-language models | [KITAB-Bench](https://aclanthology.org/2025.findings-acl.1135) authors report them well ahead of traditional OCR, while PDF-to-Markdown remains hard |

**Recommendation.** Start with RapidOCR `arabic_PP-OCRv5`, with Tesseract as the comparison baseline. Treat Arabic as **experimental**: send Arabic numeric fields to review until measured on our own invoices.

- Map Arabic-Indic digits to ASCII and apply Unicode NFKC before parsing.
- Normalise alef, alef maksura and teh marbuta **for matching only** ([CAMeL Tools functions](https://camel-tools.readthedocs.io/en/stable/api/utils/normalize.html); a few lines of code may be enough). Keep the original text for display.
- Test right-to-left word order and table column order explicitly, on both OCR and pdfplumber output.

## 3. Product entity resolution

| Layer | Method | Role |
|---|---|---|
| 1 | Normalisation (case, punctuation, units, pack sizes, Arabic folding) | Always first |
| 2 | Attribute extraction with regex and dictionaries (brand, size, unit, model number) | Hard constraints |
| 3 | [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) (MIT) | Candidate scoring, explainable |
| 4 | Embeddings via [fastembed](https://qdrant.tech/documentation/embeddings/fastembed/) or sentence-transformers ([Sentence-BERT](https://arxiv.org/html/1908.10084v1)) | Paraphrase and Arabic/English pairs |
| 5 | Fine-tuned pair classifier ([Ditto](https://arxiv.org/abs/2004.00584v3)) | Later, only with labelled pairs |

**Recommendation.** Layers 1 to 4 with fastembed (ONNX) and [paraphrase-multilingual-MiniLM-L12-v2](https://huggingface.co/Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q) (384 dimensions, Apache-2.0). Compare `multilingual-e5` only if recall is poor.

- A conflicting size, unit or model number blocks auto-match, whatever the similarity score.
- `token_set_ratio` returns 100 when one string's words are contained in the other, so it cannot be used alone ("pipe 20mm" against a longer variant).
- Auto-accept above a high threshold, review the middle band, reject below. Set thresholds on labelled pairs; store every human decision as a new label and alias.

## 4. Anomaly detection

| Method | Use | Limits |
|---|---|---|
| Robust (modified) z-score, median and MAD ([NIST](https://itl.nist.gov/div898/handbook/eda/section3/eda35h.htm), flag above 3.5) | Unit price or quantity per product and supplier | One feature at a time; needs a fallback when MAD = 0 or history is tiny |
| [Isolation Forest](https://scikit-learn.org/stable/modules/outlier_detection.html) | Multivariate, no labels | Score is relative, not a probability |
| [LOF](https://scikit-learn.org/stable/modules/outlier_detection.html) | Local density outliers | Scaling-sensitive; scoring new data needs `novelty=True` |
| [One-Class SVM](https://scikit-learn.org/stable/modules/outlier_detection.html) | Novelty detection on clean data | Sensitive to outliers in training data; needs tuning |
| Autoencoder | Large data, complex patterns | Extra dependency and tuning, harder to explain **[UNVERIFIED]** |
| XGBoost (supervised) | Only with confirmed fraud or error labels | Without labels it cannot be trained honestly |

**Recommendation.** Deterministic rules (duplicate invoice, arithmetic mismatch, off-contract price) plus robust z-score first. Add Isolation Forest as a secondary ranking signal once there is enough history. Skip LOF, One-Class SVM and autoencoders unless an evaluation shows a gain. Add XGBoost only after reviewers have produced labels.

**Explainability.** Show the facts: "unit price X, median Y over N purchases, score Z". For the forest, list the most deviating features and call them context, not the cause.
- [SHAP](https://arxiv.org/abs/1705.07874) attributes a model's output; it does not show causation or that the flag is correct.
- Shapley values have [known problems as feature importance](https://proceedings.mlr.press/v119/kumar20e.html), notably with dependent features and human interpretation.
- [TreeExplainer](https://shap.readthedocs.io/en/stable/generated/shap.TreeExplainer.html) on scikit-learn Isolation Forest was not confirmed **[UNVERIFIED]**; test before promising it.
- For high-stakes decisions, prefer [interpretable models](https://arxiv.org/abs/1811.10154v3).

## 5. Supplier risk scoring and multi-criteria evaluation

| Method | Note |
|---|---|
| Weighted sum | Transparent, easy to audit; lets a strength offset a weakness |
| AHP, TOPSIS and other MCDM | Surveyed in [Ho et al. 2010](https://ideas.repec.org/a/eee/ejores/v202y2010i1p16-24.html); more setup to explain |
| Learned risk model | Needs outcome labels we do not have |

**Recommendation.** Weighted sum of normalised criteria (delivery timeliness, quality rejects, price variance, invoice discrepancies, document validity), configurable and versioned weights, plus hard knock-out rules (for example an expired mandatory certificate).

Missing data (see the [OECD/JRC composite indicator handbook](https://knowledge4policy.ec.europa.eu/sites/default/files/jrc47008_handbook_final.pdf); its body text was not read):
- Never score missing as zero or as perfect.
- Compute over available criteria, renormalise weights, and show **coverage** (share of total weight observed).
- Below a minimum coverage, return "insufficient data" instead of a rank.
- Show the score range if the missing criteria were worst or best case.
- Require a minimum number of orders before trusting a rate.

## 6. Human in the loop

| Design | Verdict |
|---|---|
| Fully automatic | Not acceptable for payments or supplier exclusion |
| Review everything | Safe but removes the benefit |
| Route by confidence, rule failures and amount | **Recommended** |

The system proposes; a person approves. Show the source crop beside each field, allow correction, require a reason for overrides, and keep an append-only audit log (old value, new value, user, time, model version). Sample some auto-accepted items to measure silent errors. See [Amershi et al. 2019](https://www.microsoft.com/en-us/research/publication/guidelines-for-human-ai-interaction/) on designing for correction.

## 7. Three-way reconciliation

Match invoice to purchase order to goods receipt. ERP practice: [three-way matching](https://learn.microsoft.com/en-us/dynamics365/finance/accounts-payable/three-way-matching-policies) with [price tolerances](https://learn.microsoft.com/en-us/dynamics365/finance/accounts-payable/accounts-payable-invoice-matching).

| Approach | Verdict |
|---|---|
| Deterministic keys and tolerances | **Recommended core** |
| Fuzzy or embedding line matching | Only to propose line pairs when codes are missing |
| ML or LLM decides the match | No: not auditable enough |

- Match on PO number and supplier, then lines by item code, then section 3 matching.
- Compare quantity against *received* quantity, price against PO price, then tax, currency and totals. Use `Decimal`, never floats.
- Handle partial deliveries, several invoices per PO (cumulative quantity), credit notes and unit conversion.
- Output a status per line with the failing rule. Tolerances are configurable and versioned.

## 8. Public datasets

| Dataset | Content | Licence / terms | Commercial use |
|---|---|---|---|
| [FUNSD](https://guillaumejaume.github.io/FUNSD/work/) | Scanned forms | Non-commercial research and education only | No |
| [CORD](https://github.com/clovaai/cord) | Receipts (public splits total 1,000) | CC BY 4.0 | Yes, with attribution |
| [SROIE](https://arxiv.org/abs/2103.10213) | Scanned receipts | No official licence seen; [a third-party copy](https://github.com/zzzDavid/ICDAR-2019-SROIE) licenses code, not data | **[UNVERIFIED]**: do not assume |
| [WDC Products](https://webdatacommons.org/largescaleproductcorpus/wdc-products/) | Product matching pairs ([paper](https://arxiv.org/abs/2301.09521v2)) | Public download; no licence stated on the page | **[UNVERIFIED]** |
| [KITAB-Bench](https://mbzuai-oryx.github.io/KITAB-Bench/) | Arabic OCR and documents | Not checked **[UNVERIFIED]** | **[UNVERIFIED]** |

**Recommendation.** CORD for extraction smoke tests; FUNSD, SROIE and WDC for internal research only until legal review, and never committed to the repo or shipped. None of these represents our Arabic or English procurement documents, so build a small consented, anonymised golden set (invoices, POs, receipts) and measure field accuracy, line-match precision and recall, and alert precision on it.

## 9. Short reference list

1. Liu, Ting, Zhou. Isolation Forest. ICDM 2008. [record](https://researchr.org/publication/LiuTZ08)
2. Breunig et al. LOF: identifying density-based local outliers. SIGMOD 2000. [DOI](https://www.doi.org/10.1145/335191.335388)
3. Schölkopf et al. Estimating the support of a high-dimensional distribution. Neural Computation 2001. [record](https://ei.is.mpg.de/publications/970)
4. Lundberg, Lee. A unified approach to interpreting model predictions. 2017. [arXiv](https://arxiv.org/abs/1705.07874)
5. Kumar et al. Problems with Shapley-value-based explanations. ICML 2020. [PMLR](https://proceedings.mlr.press/v119/kumar20e.html)
6. Rudin. Stop explaining black box models. 2019. [arXiv](https://arxiv.org/abs/1811.10154v3)
7. Reimers, Gurevych. Sentence-BERT. 2019. [arXiv](https://arxiv.org/html/1908.10084v1)
8. Li et al. Deep entity matching with pre-trained language models (Ditto). PVLDB 2021. [PDF](https://www.vldb.org/pvldb/vol14/p50-li.pdf)
9. de Boer, Labro, Morlacchi. A review of methods supporting supplier selection. 2001. [record](https://research.utwente.nl/en/publications/a-review-of-methods-supporting-supplier-selection/)
10. Ho, Xu, Dey. Multi-criteria approaches for supplier evaluation and selection. EJOR 2010. [record](https://ideas.repec.org/a/eee/ejores/v202y2010i1p16-24.html)
11. Heakl et al. KITAB-Bench. Findings of ACL 2025. [ACL](https://aclanthology.org/2025.findings-acl.1135)
12. Amershi et al. Guidelines for human-AI interaction. CHI 2019. [record](https://www.microsoft.com/en-us/research/publication/guidelines-for-human-ai-interaction/)

## Open checks before building

- Install RapidOCR, RapidTable and fastembed on Python 3.12, arm64 and Linux, and pin versions.
- Confirm redistribution terms for the model weights we bundle in Docker images.
- Measure OCR, table and matching quality on the golden set before fixing thresholds.
