"""Supplier profiles, dashboard figures and the data assistant. Observed data only."""

import re
import statistics
from decimal import Decimal

from rapidfuzz import fuzz, process
from sqlalchemy.orm import Session

from . import models as M
from .common import as_dict, scoped
from .comparison import compare, latest_rate, supplier_history
from .costing import line_net, money
from .risk import price_points

ZERO = Decimal(0)


def to_base(db: Session, org: M.Organisation, amount: Decimal, currency: str) -> Decimal | None:
    if currency == org.base_currency:
        return amount
    rate = latest_rate(db, org, currency)
    return money(amount * rate.rate) if rate else None


def po_total(db: Session, po: M.PurchaseOrder) -> Decimal:
    lines = scoped(db, M.PurchaseOrderLine, po.org_id, M.PurchaseOrderLine.po_id == po.id)
    return money(sum((line_net(ln.quantity, ln.unit_price) for ln in lines), po.delivery_fee))


def po_outstanding(db: Session, po: M.PurchaseOrder) -> Decimal:
    """Units ordered but not yet accepted."""
    ordered = sum(
        (
            ln.quantity
            for ln in scoped(db, M.PurchaseOrderLine, po.org_id, M.PurchaseOrderLine.po_id == po.id)
        ),
        ZERO,
    )
    accepted = ZERO
    for grn in scoped(db, M.GoodsReceipt, po.org_id, M.GoodsReceipt.po_id == po.id):
        for g in scoped(db, M.GoodsReceiptLine, po.org_id, M.GoodsReceiptLine.grn_id == grn.id):
            accepted += g.quantity - g.rejected_quantity
    return max(ordered - accepted, ZERO)


def latest_reconciliations(db: Session, org_id: int) -> dict[int, M.Reconciliation]:
    return {r.invoice_id: r for r in scoped(db, M.Reconciliation, org_id)}


def supplier_profile(db: Session, supplier: M.Supplier) -> dict:
    org_id = supplier.org_id
    quotes = scoped(db, M.Quotation, org_id, M.Quotation.supplier_id == supplier.id)
    pos = scoped(db, M.PurchaseOrder, org_id, M.PurchaseOrder.supplier_id == supplier.id)
    on_time = late = 0
    received = rejected = ZERO
    for po in pos:
        for grn in scoped(db, M.GoodsReceipt, org_id, M.GoodsReceipt.po_id == po.id):
            if po.expected_date:
                on_time += grn.received_date <= po.expected_date
                late += grn.received_date > po.expected_date
            for g in scoped(db, M.GoodsReceiptLine, org_id, M.GoodsReceiptLine.grn_id == grn.id):
                received += g.quantity
                rejected += g.rejected_quantity
    recs = latest_reconciliations(db, org_id)
    invoices = scoped(db, M.Invoice, org_id, M.Invoice.supplier_id == supplier.id)
    fields = ("reference", "issue_date", "valid_until", "payment_terms", "delivery_days", "warranty_months")
    completeness = [sum(getattr(q, f) is not None for f in fields) / len(fields) for q in quotes]
    products = {p.id: p.name for p in scoped(db, M.Product, org_id)}
    history = [
        p | {"product": products[p["product_id"]]}
        for p in price_points(db, org_id)
        if p["supplier_id"] == supplier.id
    ]
    score = supplier_history(db, org_id, supplier.id)
    return {
        "supplier": as_dict(supplier),
        "contacts": [
            as_dict(c)
            for c in scoped(db, M.SupplierContact, org_id, M.SupplierContact.supplier_id == supplier.id)
        ],
        "observed": {
            "quotations": len(quotes),
            "purchase_orders": len(pos),
            "invoices": len(invoices),
            "deliveries_on_time": on_time,
            "deliveries_late": late,
            "units_received": str(received),
            "units_rejected": str(rejected),
            "invoices_with_discrepancies": sum(
                1 for i in invoices if i.id in recs and recs[i.id].status != "matched"
            ),
            "document_completeness_pct": round(100 * statistics.fmean(completeness))
            if completeness
            else None,
            "warranty_months_offered": sorted({q.warranty_months for q in quotes if q.warranty_months}),
            "performance_score": None if score is None else round(score, 1),
        },
        "price_history": sorted(history, key=lambda h: h["date"]),
        "predictions": "None. There is not enough outcome history to support a predictive model.",
    }


def dashboard(db: Session, org_id: int) -> dict:
    org = db.get(M.Organisation, org_id)
    requests = scoped(db, M.ProcurementRequest, org_id)
    pos = scoped(db, M.PurchaseOrder, org_id)
    recs = latest_reconciliations(db, org_id)
    invoices = scoped(db, M.Invoice, org_id)
    approvals = scoped(db, M.Approval, org_id, M.Approval.status == "approved")
    value, unconverted = ZERO, 0
    for po in pos:
        base = to_base(db, org, po_total(db, po), po.currency)
        if base is None:
            unconverted += 1
        else:
            value += base
    estimated = ZERO
    estimate_basis = []
    for a in approvals:
        request = db.get(M.ProcurementRequest, a.request_id)
        result = compare(db, org_id, request)
        totals = [Decimal(s["comparable_total"]) for s in result["suppliers"] if s["comparable_total"]]
        chosen = next((s for s in result["suppliers"] if s["quotation_id"] == a.quotation_id), None)
        if len(totals) > 1 and chosen and chosen["comparable_total"]:
            saving = money(statistics.median(totals) - Decimal(chosen["comparable_total"]))
            estimated += saving
            estimate_basis.append({"request": request.title, "amount": str(saving)})
    quoted_requests = {q.request_id for q in scoped(db, M.Quotation, org_id)}
    alerts = scoped(db, M.Alert, org_id, M.Alert.status == "open")
    suppliers = scoped(db, M.Supplier, org_id)
    performance = [
        {"id": s.id, "name": s.name, "score": supplier_history(db, org_id, s.id)} for s in suppliers
    ]
    return {
        "currency": org.base_currency,
        "active_requests": sum(r.status in ("open", "awaiting_approval") for r in requests),
        "purchase_order_value": str(value),
        "purchase_orders_without_rate": unconverted,
        "pending_evaluations": sum(r.status == "open" and r.id in quoted_requests for r in requests),
        "outstanding_purchase_orders": sum(po_outstanding(db, p) > 0 for p in pos),
        "unmatched_invoices": sum(1 for i in invoices if i.id not in recs or recs[i.id].status != "matched"),
        "open_alerts": len(alerts),
        "open_discrepancies": sum(a.category == "discrepancy" for a in alerts),
        "estimated_savings": str(estimated),
        "estimated_savings_basis": estimate_basis,
        "savings_definition": "Estimate: median comparable quotation minus the approved one. "
        "Realised savings are not calculated; no baseline of actual spend exists.",
        "supplier_performance": [
            p | {"score": round(p["score"], 1)} for p in performance if p["score"] is not None
        ],
    }


INTENTS = {
    "lowest_cost": [
        "which supplier offered the lowest comparable total cost",
        "cheapest quotation",
        "lowest price supplier",
    ],
    "why_ranked": [
        "why was supplier ranked first",
        "explain the ranking",
        "why did they win",
        "recommendation reason",
    ],
    "missing": ["which quotations contain missing information", "incomplete quotations"],
    "price_increase": ["show products with unusual price increases", "price rises", "which prices went up"],
    "unmatched_invoices": [
        "which invoices do not match their purchase orders",
        "unmatched invoices",
        "invoice discrepancies",
    ],
    "average_price": ["what is our historical average price for this product", "average price of"],
    "delivery_issues": [
        "which suppliers have the most delivery discrepancies",
        "late deliveries",
        "delivery problems",
    ],
}
ACTIONS = re.compile(
    r"\b(approve|pay|buy|purchase now|send|delete|create a|place (?:an )?order)\b", re.IGNORECASE
)


def ask(db: Session, org_id: int, question: str) -> dict:
    """Intent routing over database queries. No generative model, so it cannot invent figures."""
    if ACTIONS.search(question):
        return _answer(
            "I only read procurement records. Approvals and purchases are done by an authorised person "
            "on the relevant screen."
        )
    choices = {phrase: intent for intent, phrases in INTENTS.items() for phrase in phrases}
    best = process.extractOne(question.lower(), list(choices), scorer=fuzz.token_set_ratio)
    if not best or best[1] < 62:
        return _answer(
            "I can answer: lowest comparable cost, why a supplier ranked first, missing information, "
            "unusual price increases, unmatched invoices, historical average price, and delivery problems."
        )
    return HANDLERS[choices[best[0]]](db, org_id, question)


def _answer(text: str, rows: list | None = None, citations: list | None = None) -> dict:
    return {"answer": text, "rows": rows or [], "citations": citations or [], "method": "database query"}


def _comparisons(db, org_id, question):
    """The request named in the question, otherwise every request that has quotations."""
    requests = scoped(db, M.ProcurementRequest, org_id)
    named = [r for r in requests if r.title.lower() in question.lower()]
    for r in named or requests:
        result = compare(db, org_id, r)
        if result["suppliers"]:
            yield r, result


def _cite(card) -> dict:
    q = card["quotation"]
    return {
        "type": "quotation",
        "id": q["id"],
        "document_id": q["document_id"],
        "label": f"{card['supplier']['name']} {q['reference'] or ''}".strip(),
    }


def _lowest(db, org_id, question):
    rows, cites = [], []
    for request, res in _comparisons(db, org_id, question):
        card = next(
            (s for s in res["suppliers"] if s["quotation_id"] == res["lowest_cost_quotation_id"]), None
        )
        if card:
            rows.append(
                {
                    "request": request.title,
                    "supplier": card["supplier"]["name"],
                    "total": f"{res['base_currency']} {Decimal(card['comparable_total']):,.2f} "
                    "{res['basis']}",
                    "caveat": ", ".join(card["blockers"]) or "none",
                }
            )
            cites.append(_cite(card))
    text = "Lowest comparable total cost per request:" if rows else "No comparable quotations are recorded."
    return _answer(text, rows, cites)


def _why(db, org_id, question):
    rows, cites, texts = [], [], []
    for request, res in _comparisons(db, org_id, question):
        texts.append(f"{request.title}: {res['summary']}")
        top = res["suppliers"][0]
        cites.append(_cite(top))
        rows += [
            {
                "request": request.title,
                "criterion": c["label"],
                "weight": c["weight"],
                "score": "missing" if c["score"] is None else c["score"],
                "basis": c["explanation"],
            }
            for c in top["criteria"].values()
        ]
    return _answer("\n".join(texts) or "No ranked quotations yet.", rows, cites)


def _missing(db, org_id, question):
    rows, cites = [], []
    for request, res in _comparisons(db, org_id, question):
        for s in res["suppliers"]:
            if s["missing"]:
                rows.append(
                    {
                        "request": request.title,
                        "supplier": s["supplier"]["name"],
                        "missing": "; ".join(s["missing"]),
                    }
                )
                cites.append(_cite(s))
    return _answer(f"{len(rows)} quotation(s) have missing information.", rows, cites)


def _increases(db, org_id, question):
    products = {p.id: p.name for p in scoped(db, M.Product, org_id)}
    suppliers = {s.id: s.name for s in scoped(db, M.Supplier, org_id)}
    series: dict[tuple, list] = {}
    for p in sorted(price_points(db, org_id), key=lambda p: p["date"]):
        series.setdefault((p["product_id"], p["supplier_id"]), []).append(p)
    rows, cites = [], []
    for (product, supplier), points in series.items():
        if len(points) > 1 and points[-1]["price"] > points[-2]["price"] * 1.1:
            a, b = points[-2], points[-1]
            rows.append(
                {
                    "product": products[product],
                    "supplier": suppliers[supplier],
                    "previous": f"{a['price']:,.2f}",
                    "latest": f"{b['price']:,.2f}",
                    "change": f"{b['price'] / a['price'] - 1:+.0%}",
                }
            )
            cites.append({"type": "quotation", "id": b["quotation_id"], "label": suppliers[supplier]})
    return _answer(
        f"{len(rows)} price increase(s) above 10% between a supplier's consecutive quotations.", rows, cites
    )


def _invoices(db, org_id, question):
    recs = latest_reconciliations(db, org_id)
    rows, cites = [], []
    for inv in scoped(db, M.Invoice, org_id):
        rec = recs.get(inv.id)
        if rec is None or rec.status != "matched":
            rows.append(
                {
                    "invoice": inv.number,
                    "status": rec.status if rec else "not reconciled",
                    "exposure": f"{inv.currency} {rec.exposure:,.2f}" if rec else "-",
                    "issues": "; ".join(d["message"] for d in rec.result["discrepancies"]) if rec else "-",
                }
            )
            cites.append(
                {"type": "invoice", "id": inv.id, "document_id": inv.document_id, "label": inv.number}
            )
    return _answer(f"{len(rows)} invoice(s) are not fully matched.", rows, cites)


def _average(db, org_id, question):
    products = {p.id: p.name for p in scoped(db, M.Product, org_id)}
    if not products:
        return _answer("No products are recorded yet.")
    # Count the product's words that appear in the question; model codes (with digits) count double.
    asked = set(re.findall(r"[a-z0-9]+", question.lower()))
    overlap = sorted(
        (
            (
                sum(
                    2 if any(c.isdigit() for c in w) else 1
                    for w in asked & set(re.findall(r"[a-z0-9]+", n.lower()))
                    if len(w) > 2
                ),
                i,
            )
            for i, n in products.items()
        ),
        reverse=True,
    )
    if overlap[0][0] < 2 or (len(overlap) > 1 and overlap[1][0] == overlap[0][0]):
        return _answer("Name the product more precisely. Recorded products: " + "; ".join(products.values()))
    product_id = overlap[0][1]
    points = [p for p in price_points(db, org_id) if p["product_id"] == product_id]
    if not points:
        return _answer(f"No quoted prices are recorded for {products[product_id]}.")
    org = db.get(M.Organisation, org_id)
    mean = statistics.fmean(p["price"] for p in points)
    return _answer(
        f"Average quoted unit price for {products[product_id]}: {org.base_currency} {mean:,.2f} "
        f"over {len(points)} quotation line(s). Foreign prices use the latest recorded exchange rate.",
        citations=[
            {"type": "quotation", "id": p["quotation_id"], "label": f"Quotation {p['quotation_id']}"}
            for p in points
        ],
    )


def _delivery(db, org_id, question):
    rows = []
    for s in scoped(db, M.Supplier, org_id):
        o = supplier_profile(db, s)["observed"]
        short = sum(
            po_outstanding(db, p) > 0
            and bool(scoped(db, M.GoodsReceipt, org_id, M.GoodsReceipt.po_id == p.id))
            for p in scoped(db, M.PurchaseOrder, org_id, M.PurchaseOrder.supplier_id == s.id)
        )
        problems = o["deliveries_late"] + short + (Decimal(o["units_rejected"]) > 0)
        if problems:
            rows.append(
                {
                    "supplier": s.name,
                    "late": o["deliveries_late"],
                    "short_deliveries": short,
                    "units_rejected": o["units_rejected"],
                }
            )
    rows.sort(key=lambda r: -(r["late"] + r["short_deliveries"]))
    return _answer(
        f"{len(rows)} supplier(s) have recorded delivery problems."
        if rows
        else "No delivery problems are recorded.",
        rows,
    )


HANDLERS = {
    "lowest_cost": _lowest,
    "why_ranked": _why,
    "missing": _missing,
    "price_increase": _increases,
    "unmatched_invoices": _invoices,
    "average_price": _average,
    "delivery_issues": _delivery,
}
