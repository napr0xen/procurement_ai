"""Field and line-item precision/recall on synthetic quotations.  python -m ml.eval_extraction"""

import json
import random
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path

from app.documents import layout, parse

from . import synth


def same(name: str, got: str, want: str) -> bool:
    if name in ("total", "vat", "quantity", "unit_price"):
        return Decimal(got) == Decimal(want)
    squash = lambda s: "".join(s.lower().split())
    return squash(got) == squash(want)


def unseen_wording(spec: dict, truth: dict, rng: random.Random):
    """Wording deliberately absent from the parser's rules. Do not tune the parser against this set."""
    f = truth["fields"]
    spec = spec | {
        "head": [
            (rng.choice(["Our Ref", "Offer No"]), f["reference"]),
            ("Dated", f["issue_date"]),
            ("Offer open until", f["valid_until"]),
        ],
        "terms": [
            (rng.choice(["Settlement", "Credit"]), f["payment_terms"]),
            (rng.choice(["Dispatch", "Supply period"]), f"{f['delivery_days']} days"),
            (rng.choice(["Covered for", "Defects liability"]), f"{f['warranty_months']} months"),
        ],
    }
    return spec, truth


def run(kind: str, n: int, seed: int) -> dict:
    rng = random.Random(seed)
    c: Counter = Counter()
    per_field: dict[str, Counter] = {}
    start = time.perf_counter()
    for _ in range(n):
        spec, truth = synth.random_spec(rng)
        if kind == "holdout":
            spec, truth = unseen_wording(spec, truth, rng)
        data = synth.pdf(spec) if kind != "xlsx" else synth.xlsx(spec)
        kind_mime = "pdf" if kind == "holdout" else kind
        mime = "application/pdf" if kind_mime == "pdf" else ""
        if kind == "scan":
            data, mime = synth.scan(data, rng), "image/png"
        if kind == "xlsx":
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        rows, _, _ = layout.read(data, mime)
        got = parse.parse(rows)
        c["type_ok"] += got.doc_type == truth["doc_type"]
        if kind == "xlsx":
            del truth["fields"]["currency"]  # the spreadsheet never states one
        for name, want in truth["fields"].items():
            f = per_field.setdefault(name, Counter())
            f["want"] += 1
            if name in got.fields:
                f["found"] += 1
                f["ok"] += same(name, got.fields[name].value, want)
        c["lines_want"] += len(truth["lines"])
        c["lines_got"] += len(got.lines)
        for want_line, got_line in zip(truth["lines"], got.lines, strict=False):
            ok = all(
                k in got_line and same(k, got_line[k].value, want_line[k]) for k in ("quantity", "unit_price")
            )
            c["lines_ok"] += ok
            c["desc_ok"] += "description" in got_line and same(
                "description", got_line["description"].value, want_line["description"]
            )
    want = sum(f["want"] for f in per_field.values())
    found = sum(f["found"] for f in per_field.values())
    ok = sum(f["ok"] for f in per_field.values())
    return {
        "documents": n,
        "seed": seed,
        "seconds_per_document": round((time.perf_counter() - start) / n, 2),
        "classification_accuracy": round(c["type_ok"] / n, 3),
        "field_precision": round(ok / max(found, 1), 3),
        "field_recall": round(ok / want, 3),
        "line_precision": round(c["lines_ok"] / max(c["lines_got"], 1), 3),
        "line_recall": round(c["lines_ok"] / c["lines_want"], 3),
        "description_exact": round(c["desc_ok"] / c["lines_want"], 3),
        "field_recall_by_name": {k: round(v["ok"] / v["want"], 3) for k, v in per_field.items()},
    }


if __name__ == "__main__":
    results = {
        k: run(k, n, seed=2026) for k, n in (("pdf", 100), ("xlsx", 100), ("scan", 40), ("holdout", 50))
    }
    Path("ml/results").mkdir(exist_ok=True)
    Path("ml/results/extraction.json").write_text(json.dumps(results, indent=2))
    print(json.dumps(results, indent=2))
