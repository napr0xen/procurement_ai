"""Three-way match: purchase order, goods received, invoice. Flags only; never approves or pays."""

import re
from decimal import Decimal

from sqlalchemy.orm import Session

from . import models as M
from .common import scoped
from .costing import discount_factor, money

ZERO = Decimal(0)


def normal_number(number: str) -> str:
    return re.sub(r"[^a-z0-9]", "", number.lower())


def duplicates_of(db: Session, inv: M.Invoice) -> list[M.Invoice]:
    """Earlier invoices from the same supplier that look like this one."""
    lines = lambda i: sorted(
        (ln.description, ln.quantity, ln.unit_price)
        for ln in scoped(db, M.InvoiceLine, i.org_id, M.InvoiceLine.invoice_id == i.id)
    )
    mine = lines(inv)
    return [
        o
        for o in scoped(
            db, M.Invoice, inv.org_id, M.Invoice.supplier_id == inv.supplier_id, M.Invoice.id != inv.id
        )
        # An invoice already cleared counts even if it arrived later.
        if (o.id < inv.id or o.status == "cleared")
        and (
            normal_number(o.number) == normal_number(inv.number)
            or (o.invoice_date == inv.invoice_date and lines(o) == mine)
        )
    ]


def reconcile(db: Session, inv: M.Invoice) -> M.Reconciliation:
    org = db.get(M.Organisation, inv.org_id)
    price_tol, qty_tol = org.price_tolerance_pct / 100, org.qty_tolerance_pct / 100
    lines = scoped(db, M.InvoiceLine, org.id, M.InvoiceLine.invoice_id == inv.id)
    po = db.get(M.PurchaseOrder, inv.po_id) if inv.po_id else None
    issues: list[dict] = []
    rows: list[dict] = []

    def issue(code, message, exposure=ZERO, **evidence):
        issues.append(
            {
                "code": code,
                "message": message,
                "exposure": str(money(exposure)),
                "evidence": {k: str(v) for k, v in evidence.items()},
            }
        )

    goods = sum((ln.quantity * ln.unit_price for ln in lines), ZERO)
    net = money(goods - inv.discount + inv.delivery_fee)
    factor = discount_factor([(Decimal(1), goods)], inv.discount)  # compare prices after header discount
    rate = po.vat_rate if po else org.vat_rate
    dups = duplicates_of(db, inv)
    if dups:
        issue(
            "duplicate_invoice",
            f"Looks like a repeat of invoice {dups[0].number} (record {dups[0].id})",
            net,
            earlier_invoice_id=dups[0].id,
        )
    matched = 0
    if po is None:
        issue("no_purchase_order", "No purchase order is linked to this invoice", net)
    else:
        if po.supplier_id != inv.supplier_id:
            issue("supplier_mismatch", "Invoice supplier differs from the purchase order supplier", net)
        if po.currency != inv.currency:
            issue("currency_mismatch", f"Invoice in {inv.currency}, order in {po.currency}", net)
        po_lines = {
            p.id: p for p in scoped(db, M.PurchaseOrderLine, org.id, M.PurchaseOrderLine.po_id == po.id)
        }
        received = dict.fromkeys(po_lines, ZERO)
        for grn in scoped(db, M.GoodsReceipt, org.id, M.GoodsReceipt.po_id == po.id):
            for g in scoped(db, M.GoodsReceiptLine, org.id, M.GoodsReceiptLine.grn_id == grn.id):
                received[g.po_line_id] += g.quantity - g.rejected_quantity
        # Quantities already billed by earlier invoices on the same order (disputed and repeats excluded).
        billed = dict.fromkeys(po_lines, ZERO)
        delivery_billed = inv.delivery_fee
        for other in scoped(db, M.Invoice, org.id, M.Invoice.po_id == po.id, M.Invoice.id != inv.id):
            counts = other.status == "cleared" or (
                other.id < inv.id and other.status != "disputed" and not duplicates_of(db, other)
            )
            if counts:
                delivery_billed += other.delivery_fee
                for ln in scoped(db, M.InvoiceLine, org.id, M.InvoiceLine.invoice_id == other.id):
                    if ln.po_line_id:
                        billed[ln.po_line_id] += ln.quantity
        if inv.delivery_fee and delivery_billed > po.delivery_fee + Decimal("0.01"):
            issue(
                "delivery_charge_mismatch",
                f"Delivery billed {delivery_billed:,.2f} against {po.delivery_fee:,.2f} on the order",
                min(delivery_billed - po.delivery_fee, inv.delivery_fee),
            )
        for ln in lines:
            unit_price = ln.unit_price * factor
            p = po_lines.get(ln.po_line_id)
            if p is None:
                issue(
                    "unmatched_line",
                    f"“{ln.description}” is not on the purchase order",
                    ln.quantity * ln.unit_price,
                )
                rows.append(
                    {"description": ln.description, "invoiced": str(ln.quantity), "status": "unmatched"}
                )
                continue
            matched += 1
            available = max(received[p.id] - billed[p.id], ZERO)
            billed[p.id] += ln.quantity
            excess = max(ln.quantity - available * (1 + qty_tol), ZERO)
            excess = ln.quantity - available if excess else ZERO
            found_before = len(issues)
            if excess:
                issue(
                    "quantity_over_received",
                    f"{p.description}: billed {ln.quantity.normalize():f}, only {available.normalize():f} "
                    "received "
                    f"and not yet billed ({excess.normalize():f} unit discrepancy, potential overbilling)",
                    excess * unit_price,
                    ordered=p.quantity,
                    received=received[p.id],
                    invoiced=billed[p.id],
                )
            if billed[p.id] > p.quantity * (1 + qty_tol):
                issue(
                    "quantity_over_ordered",
                    f"{p.description}: billed {billed[p.id].normalize():f} "
                    f"against an order of {p.quantity.normalize():f}",
                    ZERO if excess else (billed[p.id] - p.quantity) * unit_price,
                )
            if abs(unit_price - p.unit_price) > p.unit_price * price_tol + Decimal("0.001"):
                over = (unit_price - p.unit_price) * (ln.quantity - excess)
                issue(
                    "unit_price_mismatch",
                    f"{p.description}: unit price {unit_price:,.2f} against ordered {p.unit_price:,.2f}",
                    max(over, ZERO),
                    ordered=p.unit_price,
                    invoiced=money(unit_price),
                )
            rows.append(
                {
                    "description": p.description,
                    "ordered": str(p.quantity),
                    "received": str(received[p.id]),
                    "invoiced": str(ln.quantity),
                    "po_price": str(p.unit_price),
                    "invoice_price": str(money(unit_price)),
                    "status": "matched" if len(issues) == found_before else "discrepancy",
                }
            )
    for label, stated, expected in (
        ("VAT", inv.stated_vat, money(net * rate / 100)),
        ("total", inv.stated_total, money(net * (1 + rate / 100))),
    ):
        if stated is not None and abs(stated - expected) > Decimal(1):
            issue(
                "tax_or_total_mismatch",
                f"Stated {label} {stated:,.2f}, expected {expected:,.2f}",
                max(stated - expected, ZERO) if label == "total" else ZERO,
            )
    status = "matched" if not issues else "partial" if matched else "unmatched"
    exposure = sum((Decimal(i["exposure"]) for i in issues), ZERO)
    if dups:  # the whole amount is at risk once; do not add line-level exposure on top
        exposure = net
    action = {
        "matched": "No discrepancy found. An authorised person can clear it for payment.",
        "partial": "Hold payment. Investigate the discrepancies with receiving and the supplier.",
        "unmatched": "Hold payment. Link the correct purchase order or return the invoice to the supplier.",
    }[status]
    rec = M.Reconciliation(
        org_id=org.id,
        invoice_id=inv.id,
        status=status,
        exposure=money(exposure),
        result={
            "lines": rows,
            "discrepancies": issues,
            "next_action": action,
            "currency": inv.currency,
            "net": str(net),
        },
    )
    db.add(rec)
    db.flush()
    return rec
