"""Rule checks and statistical outliers. Findings are prompts for review, never accusations."""

import statistics
from datetime import date
from decimal import Decimal
from itertools import combinations

from rapidfuzz import fuzz
from sqlalchemy.orm import Session

from . import models as M
from .anomaly import THRESHOLD, robust_z
from .common import scoped
from .comparison import compare, latest_rate
from .reconcile import normal_number


def price_points(db: Session, org_id: int) -> list[dict]:
    """Every observed quoted unit price with a confirmed product, converted to base currency."""
    org = db.get(M.Organisation, org_id)
    items = {i.id: i for i in scoped(db, M.RequestItem, org_id)}
    quotes = {q.id: q for q in scoped(db, M.Quotation, org_id)}
    rates: dict[str, Decimal | None] = {org.base_currency: Decimal(1)}
    out = []
    for ln in scoped(db, M.QuotationLine, org_id, M.QuotationLine.match_status.in_(["auto", "confirmed"])):
        q, item = quotes[ln.quotation_id], items.get(ln.request_item_id)
        if not item or not item.product_id or ln.unit_price is None:
            continue
        currency = q.currency or org.base_currency
        if currency not in rates:
            rate = latest_rate(db, org, currency)
            rates[currency] = rate.rate if rate else None
        if rates[currency] is None:
            continue
        out.append(
            {
                "product_id": item.product_id,
                "supplier_id": q.supplier_id,
                "quotation_id": q.id,
                "request_id": q.request_id,
                "date": q.issue_date or q.created_at.date(),
                "price": float(ln.unit_price * rates[currency]),
            }
        )
    return out


def scan(db: Session, org_id: int, today: date | None = None) -> list[M.Alert]:
    """Recompute findings and add the new ones. Reviewed alerts are never overwritten."""
    org = db.get(M.Organisation, org_id)
    found: list[dict] = []

    def add(category, code, severity, subject_type, subject_id, message, key="", **evidence):
        found.append(
            dict(
                category=category,
                code=code,
                severity=severity,
                subject_type=subject_type,
                subject_id=subject_id,
                message=message,
                evidence={k: str(v) for k, v in evidence.items()},
                fingerprint=f"{code}:{subject_type}:{subject_id}:{key}"[:200],
            )
        )

    docs = scoped(db, M.Document, org_id)
    seen: dict[str, M.Document] = {}
    for d in docs:
        if d.sha256 in seen:
            add(
                "rule",
                "duplicate_document",
                "medium",
                "Document",
                d.id,
                f"{d.filename} is byte-for-byte identical to {seen[d.sha256].filename}",
                earlier_document_id=seen[d.sha256].id,
            )
        else:
            seen[d.sha256] = d

    suppliers = {s.id: s.name for s in scoped(db, M.Supplier, org_id)}
    quotes = scoped(db, M.Quotation, org_id)
    for a, b in combinations(quotes, 2):
        if (
            a.supplier_id == b.supplier_id
            and a.reference
            and b.reference
            and normal_number(a.reference) == normal_number(b.reference)
        ):
            add(
                "rule",
                "duplicate_quotation",
                "medium",
                "Quotation",
                b.id,
                f"Quotation {b.reference} from {suppliers[b.supplier_id]} was received twice",
                earlier_quotation_id=a.id,
            )

    texts = {r.document_id: r.text for r in scoped(db, M.ExtractionRun, org_id)}
    lines_of = {
        q.id: scoped(db, M.QuotationLine, org_id, M.QuotationLine.quotation_id == q.id) for q in quotes
    }
    for a, b in combinations(quotes, 2):
        if a.request_id != b.request_id or a.supplier_id == b.supplier_id:
            continue
        same_prices = len(lines_of[a.id]) > 1 and sorted(x.unit_price or 0 for x in lines_of[a.id]) == sorted(
            x.unit_price or 0 for x in lines_of[b.id]
        )
        ta, tb = texts.get(a.document_id, ""), texts.get(b.document_id, "")
        similarity = fuzz.ratio(ta, tb) if ta and tb else 0
        if same_prices or similarity >= 90:
            add(
                "risk",
                "similar_submissions",
                "high",
                "Quotation",
                b.id,
                f"Submissions from {suppliers[a.supplier_id]} and {suppliers[b.supplier_id]} are unusually "
                "alike. "
                "This can be innocent (same distributor or template); check before drawing conclusions.",
                key=str(a.id),
                identical_unit_prices=same_prices,
                text_similarity=round(similarity, 1),
            )

    for request in scoped(db, M.ProcurementRequest, org_id):
        for s in compare(db, org_id, request, today)["suppliers"]:
            qid, name = s["quotation_id"], s["supplier"]["name"]
            if s["missing"]:
                add(
                    "rule",
                    "missing_information",
                    "low",
                    "Quotation",
                    qid,
                    f"{name}: {'; '.join(s['missing'])}",
                )
            for item in s["items"]:
                bad = [d for d in item["differences"] if d["status"] == "mismatch"]
                if bad:
                    add(
                        "discrepancy",
                        "specification_mismatch",
                        "high",
                        "Quotation",
                        qid,
                        f"{name}: "
                        + "; ".join(f"{d['spec']} is {d['offered']}, required {d['required']}" for d in bad),
                        key=str(item["request_item_id"]),
                    )
            for risk in s["risks"]:
                code = (
                    "expired_quotation"
                    if "expired" in risk
                    else "payment_terms"
                    if "advance" in risk
                    else "document_arithmetic"
                    if "Stated" in risk
                    else None
                )
                if code:
                    add("rule", code, "medium", "Quotation", qid, f"{name}: {risk}", key=risk[:40])

    points = price_points(db, org_id)
    for p in points:
        history = [
            o["price"]
            for o in points
            if o["product_id"] == p["product_id"]
            and o["request_id"] != p["request_id"]
            and o["date"] <= p["date"]
        ]
        if (z := robust_z(p["price"], history)) and abs(z[0]) > THRESHOLD:
            add(
                "statistical",
                "price_outlier",
                "high",
                "Quotation",
                p["quotation_id"],
                f"{suppliers[p['supplier_id']]} quotes {p['price']:,.2f} {org.base_currency}, "
                f"{(p['price'] / z[1] - 1):+.0%} against the historical median {z[1]:,.2f}",
                key=str(p["product_id"]),
                robust_z=round(z[0], 2),
                history_points=len(history),
            )
        peers = [
            o["price"]
            for o in points
            if o["product_id"] == p["product_id"] and o["request_id"] == p["request_id"]
        ]
        if len(peers) >= 3 and abs(p["price"] / statistics.median(peers) - 1) > 0.25:
            add(
                "statistical",
                "price_spread",
                "medium",
                "Quotation",
                p["quotation_id"],
                f"{suppliers[p['supplier_id']]} is {(p['price'] / statistics.median(peers) - 1):+.0%} from "
                "the median "
                "of the quotations for this request",
                key=str(p["product_id"]),
                peers=len(peers),
            )
        earlier = [
            o
            for o in points
            if o["product_id"] == p["product_id"]
            and o["supplier_id"] == p["supplier_id"]
            and o["request_id"] != p["request_id"]
            and o["date"] < p["date"]
        ]
        if earlier:
            last = max(earlier, key=lambda o: o["date"])["price"]
            if abs(p["price"] / last - 1) > 0.15:
                add(
                    "statistical",
                    "supplier_price_change",
                    "medium",
                    "Quotation",
                    p["quotation_id"],
                    f"{suppliers[p['supplier_id']]} changed price by {(p['price'] / last - 1):+.0%} since "
                    "their "
                    "previous quotation",
                    key=str(p["product_id"]),
                    previous=round(last, 2),
                )

    for inv in scoped(db, M.Invoice, org_id):
        recs = scoped(db, M.Reconciliation, org_id, M.Reconciliation.invoice_id == inv.id)
        for d in recs[-1].result["discrepancies"] if recs else []:
            category = "rule" if d["code"] in ("duplicate_invoice", "no_purchase_order") else "discrepancy"
            add(
                category,
                d["code"],
                "high",
                "Invoice",
                inv.id,
                f"Invoice {inv.number}: {d['message']}",
                key=d["message"][:60],
                exposure=d["exposure"],
            )

    known = {a.fingerprint: a for a in scoped(db, M.Alert, org_id)}
    for f in found:
        if f["fingerprint"] not in known:
            known[f["fingerprint"]] = alert = M.Alert(org_id=org_id, **f)
            db.add(alert)
    # Unreviewed findings that no longer hold (corrected data) are removed.
    current = {f["fingerprint"] for f in found}
    for fp, alert in known.items():
        if fp not in current and alert.status == "open":
            db.delete(alert)
    db.flush()
    return scoped(db, M.Alert, org_id)
