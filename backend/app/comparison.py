"""Live comparison of a request's quotations."""

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from . import costing, scoring
from . import models as M
from .common import as_dict, scoped
from .ingest import request_item_texts
from .matching import extract, spec_differences

MIN_OUTCOMES = 3


def latest_rate(db: Session, org: M.Organisation, currency: str) -> M.ExchangeRate | None:
    rates = scoped(
        db,
        M.ExchangeRate,
        org.id,
        M.ExchangeRate.currency == currency,
        M.ExchangeRate.base == org.base_currency,
        order=M.ExchangeRate.as_of,
    )
    return rates[-1] if rates else None


def weights_for(db: Session, org_id: int, request_id: int | None) -> dict[str, Decimal]:
    out = dict(scoring.DEFAULT_WEIGHTS)
    for rid in [None, request_id] if request_id else [None]:
        rows = scoped(
            db,
            M.CriterionWeight,
            org_id,
            M.CriterionWeight.request_id.is_(None) if rid is None else M.CriterionWeight.request_id == rid,
        )
        out |= {r.key: r.weight for r in rows}
    return out


def supplier_history(db: Session, org_id: int, supplier_id: int) -> float | None:
    """Share of observed deliveries on time and invoices without discrepancy.

    None below MIN_OUTCOMES: one late truck or one open query is not a track record."""
    outcomes: list[bool] = []
    for po in scoped(db, M.PurchaseOrder, org_id, M.PurchaseOrder.supplier_id == supplier_id):
        if po.expected_date:
            for grn in scoped(db, M.GoodsReceipt, org_id, M.GoodsReceipt.po_id == po.id):
                outcomes.append(grn.received_date <= po.expected_date)
    for inv in scoped(db, M.Invoice, org_id, M.Invoice.supplier_id == supplier_id):
        recs = scoped(db, M.Reconciliation, org_id, M.Reconciliation.invoice_id == inv.id)
        if recs:
            outcomes.append(recs[-1].status == "matched")
    return 100 * sum(outcomes) / len(outcomes) if len(outcomes) >= MIN_OUTCOMES else None


def compare(db: Session, org_id: int, request: M.ProcurementRequest, today: date | None = None) -> dict:
    today = today or date.today()
    org = db.get(M.Organisation, org_id)
    items = scoped(db, M.RequestItem, org_id, M.RequestItem.request_id == request.id)
    requested = {i.id: i.quantity for i in items}
    wanted = {i: extract(text) for i, text in request_item_texts(items)}
    offers, cards = [], {}
    for q in scoped(db, M.Quotation, org_id, M.Quotation.request_id == request.id):
        supplier = db.get(M.Supplier, q.supplier_id)
        lines = scoped(
            db, M.QuotationLine, org_id, M.QuotationLine.quotation_id == q.id, order=M.QuotationLine.line_no
        )
        # Only automatic or human-confirmed matches take part in the calculation.
        usable = [ln for ln in lines if ln.match_status in ("auto", "confirmed")]
        offer = costing.Offer(
            [costing.Line(ln.request_item_id, ln.quantity, ln.unit_price, ln.discount_pct) for ln in usable]
            + [
                costing.Line(None, ln.quantity, ln.unit_price, ln.discount_pct)
                for ln in lines
                if ln not in usable
            ],
            q.discount,
            q.delivery_fee,
            q.vat_rate,
            q.prices_include_vat,
            q.stated_subtotal,
            q.stated_vat,
            q.stated_total,
        )
        c = costing.cost(offer, requested, org.vat_rate)
        currency = q.currency or org.base_currency
        total = c.total_inc_vat if org.compare_incl_vat else c.total_ex_vat
        fx, base_total, missing = None, total, []
        if currency != org.base_currency:
            rate = latest_rate(db, org, currency)
            if rate:
                fx = {"rate": str(rate.rate), "as_of": rate.as_of.isoformat(), "source": rate.source}
                base_total = costing.money(total * rate.rate)
            else:
                base_total = None
                missing.append(f"No exchange rate recorded for {currency} to {org.base_currency}")
        if not c.complete:
            base_total = None
        if not q.currency:
            missing.append(f"Currency not stated; {org.base_currency} assumed")

        per_item, met, checked = [], 0, 0
        for item in items:
            line = next((ln for ln in usable if ln.request_item_id == item.id), None)
            checked += 1
            diffs = []
            if line:
                met += 1
                diffs = spec_differences(wanted[item.id], extract(line.description))
                checked += len(wanted[item.id].specs)
                met += len(wanted[item.id].specs)
                for d in diffs:
                    if d["status"] == "mismatch":
                        met -= 1
                    elif d["status"] == "not_stated":  # unknown is not the same as wrong
                        met -= 1
                        checked -= 1
                        missing.append(f"{d['spec']} not stated for “{item.description}”")
            else:
                missing.append(f"No confirmed price for “{item.description}”")
            per_item.append(
                {
                    "request_item_id": item.id,
                    "line": None if not line else as_dict(line),
                    "line_total": None
                    if not line or line.unit_price is None
                    else str(costing.line_net(item.quantity, line.unit_price, line.discount_pct)),
                    "differences": diffs,
                }
            )
        for label, value in (
            ("Warranty", q.warranty_months),
            ("Delivery lead time", q.delivery_days),
            ("Payment terms", q.payment_terms),
            ("Validity date", q.valid_until),
            ("Quotation reference", q.reference),
        ):
            if value is None:
                missing.append(f"{label} not stated")
        expired = bool(q.valid_until and q.valid_until < today)
        pending = [ln.id for ln in lines if ln.match_status == "review"]
        risks = list(c.issues)
        if expired:
            risks.append(f"Quotation expired on {q.valid_until}")
        _, advance = scoring.credit_days(q.payment_terms)
        if advance > org.max_advance_pct:
            risks.append(
                f"{advance}% advance payment requested (policy limit {org.max_advance_pct.normalize():f}%)"
            )
        if pending:
            risks.append(f"{len(pending)} product match(es) need confirmation")
        offers.append(
            {
                "id": q.id,
                "total": base_total,
                "compliance": met / checked if checked else None,
                "delivery_days": q.delivery_days,
                "warranty_months": q.warranty_months,
                "payment_terms": q.payment_terms,
                "history": supplier_history(db, org_id, supplier.id),
                "expired": expired,
                "unconfirmed_matches": bool(pending),
            }
        )
        cards[q.id] = {
            "quotation": as_dict(q),
            "supplier": {"id": supplier.id, "name": supplier.name},
            "currency": currency,
            "cost": {
                k: str(getattr(c, k))
                for k in ("net_goods", "discount", "delivery", "vat", "total_ex_vat", "total_inc_vat")
            },
            "comparable_total": None if base_total is None else str(base_total),
            "exchange_rate": fx,
            "items": per_item,
            "notes": c.notes,
            "missing": missing,
            "risks": risks,
            "unmatched_lines": [as_dict(ln) for ln in lines if ln.match_status in ("review", "unmatched")],
        }
    weights = weights_for(db, org_id, request.id)
    ranked = scoring.evaluate(offers, weights, request.min_warranty_months, request.max_delivery_days)
    suppliers = [r | cards[r["quotation_id"]] for r in ranked]
    priced = [s for s in suppliers if s["comparable_total"]]
    lowest = min(priced, key=lambda s: Decimal(s["comparable_total"]))["quotation_id"] if priced else None
    return {
        "request": as_dict(request),
        "items": [as_dict(i) for i in items],
        "base_currency": org.base_currency,
        "basis": "including VAT" if org.compare_incl_vat else "excluding VAT",
        "weights": {k: float(v) for k, v in weights.items()},
        "suppliers": suppliers,
        "lowest_cost_quotation_id": lowest,
        "summary": _summary(suppliers, lowest, org.base_currency),
    }


def _summary(suppliers: list[dict], lowest: int | None, base: str) -> str:
    if not suppliers:
        return "No quotations yet."
    top = suppliers[0]
    if not top["eligible"]:
        reasons = "; ".join(f"{s['supplier']['name']}: {', '.join(s['blockers'])}" for s in suppliers)
        return f"No quotation can be recommended yet. {reasons}."
    strengths = sorted(
        (c for c in top["criteria"].values() if c["score"] is not None),
        key=lambda c: -c["score"] * c["weight"],
    )[:3]
    text = (
        f"{top['supplier']['name']} ranks first with {top['score']}/100 ({top['confidence']} confidence). "
        + "Main factors: "
        + "; ".join(f"{c['label'].lower()} – {c['explanation']}" for c in strengths)
        + "."
    )
    if lowest and lowest != top["quotation_id"]:
        cheap = next(s for s in suppliers if s["quotation_id"] == lowest)
        diff = Decimal(top["comparable_total"]) - Decimal(cheap["comparable_total"])
        why = ", ".join(cheap["blockers"]) or "it scores lower overall"
        text += f" {cheap['supplier']['name']} is {base} {diff:,.2f} cheaper, but {why}."
    return text
