"""Orders, receipts, invoices, reconciliation, risk, analytics and the assistant."""

from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import insights, risk
from .. import models as M
from ..common import as_dict, audit, get_or_404, scoped
from ..costing import discount_factor
from ..db import get_db
from ..ingest import match_po_lines
from ..reconcile import reconcile
from ..security import Principal, require
from .procurement import lock_request

router = APIRouter(prefix="/api")
read, finance, procure = require("read"), require("finance"), require("procure")


class OrderLineIn(BaseModel):
    description: str = Field(min_length=1, max_length=1000)
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)


class OrderIn(BaseModel):
    number: str = Field(min_length=1, max_length=100)
    supplier_id: int
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    vat_rate: Decimal = Field(ge=0, le=100)
    order_date: date | None = None
    expected_date: date | None = None
    delivery_fee: Decimal = Field(Decimal(0), ge=0)
    lines: list[OrderLineIn] = Field(min_length=1, max_length=500)


class FromApproval(BaseModel):
    number: str = Field(min_length=1, max_length=100)
    expected_date: date | None = None


class ReceiptLineIn(BaseModel):
    po_line_id: int
    quantity: Decimal = Field(ge=0)
    rejected_quantity: Decimal = Field(Decimal(0), ge=0)


class ReceiptIn(BaseModel):
    number: str = Field(min_length=1, max_length=100)
    received_date: date
    lines: list[ReceiptLineIn] = Field(min_length=1, max_length=500)


class InvoiceIn(BaseModel):
    number: str = Field(min_length=1, max_length=100)
    supplier_id: int
    po_id: int | None = None
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    invoice_date: date | None = None
    discount: Decimal = Field(Decimal(0), ge=0)
    delivery_fee: Decimal = Field(Decimal(0), ge=0)
    stated_vat: Decimal | None = Field(None, ge=0)
    stated_total: Decimal | None = Field(None, ge=0)
    lines: list[OrderLineIn] = Field(min_length=1, max_length=500)


class InvoiceStatus(BaseModel):
    status: Literal["cleared", "held", "disputed"]
    note: str | None = Field(None, max_length=2000)


class AlertReview(BaseModel):
    status: Literal["confirmed", "dismissed", "open"]
    note: str | None = Field(None, max_length=2000)


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)


def _order_view(db: Session, po: M.PurchaseOrder, supplier_names: dict) -> dict:
    lines = scoped(db, M.PurchaseOrderLine, po.org_id, M.PurchaseOrderLine.po_id == po.id)
    receipts = scoped(db, M.GoodsReceipt, po.org_id, M.GoodsReceipt.po_id == po.id)
    received = {ln.id: Decimal(0) for ln in lines}
    grns = []
    for g in receipts:
        glines = scoped(db, M.GoodsReceiptLine, po.org_id, M.GoodsReceiptLine.grn_id == g.id)
        for x in glines:
            received[x.po_line_id] += x.quantity - x.rejected_quantity
        grns.append(as_dict(g, lines=[as_dict(x) for x in glines]))
    return as_dict(
        po,
        supplier=supplier_names[po.supplier_id],
        total=str(insights.po_total(db, po)),
        outstanding=str(insights.po_outstanding(db, po)),
        lines=[as_dict(ln, received=str(received[ln.id])) for ln in lines],
        receipts=grns,
    )


def _suppliers(db: Session, org_id: int) -> dict[int, str]:
    return {s.id: s.name for s in scoped(db, M.Supplier, org_id)}


@router.get("/purchase-orders")
def orders(p: Principal = Depends(read), db: Session = Depends(get_db)):
    names = _suppliers(db, p.org_id)
    return [
        _order_view(db, po, names)
        for po in scoped(db, M.PurchaseOrder, p.org_id, order=M.PurchaseOrder.id.desc())
    ]


def _unique_po(db: Session, org_id: int, number: str):
    if db.scalar(
        select(M.PurchaseOrder.id).where(M.PurchaseOrder.org_id == org_id, M.PurchaseOrder.number == number)
    ):
        raise HTTPException(409, f"Purchase order {number} already exists")


@router.post("/purchase-orders", status_code=201)
def create_order(body: OrderIn, p: Principal = Depends(finance), db: Session = Depends(get_db)):
    get_or_404(db, M.Supplier, body.supplier_id, p.org_id)
    _unique_po(db, p.org_id, body.number)
    po = M.PurchaseOrder(org_id=p.org_id, **body.model_dump(exclude={"lines"}))
    db.add(po)
    db.flush()
    db.add_all(
        M.PurchaseOrderLine(org_id=p.org_id, po_id=po.id, line_no=n, **ln.model_dump())
        for n, ln in enumerate(body.lines, 1)
    )
    audit(db, p.org_id, p.user.id, "purchase_order.created", po)
    db.commit()
    return as_dict(po)


@router.post("/approvals/{approval_id}/purchase-order", status_code=201)
def order_from_approval(
    approval_id: int, body: FromApproval, p: Principal = Depends(procure), db: Session = Depends(get_db)
):
    a = get_or_404(db, M.Approval, approval_id, p.org_id)
    lock_request(db, a.request_id)
    if a.status != "approved":
        raise HTTPException(409, "Only an approved quotation can become a purchase order")
    if db.scalar(
        select(M.PurchaseOrder.id).where(
            M.PurchaseOrder.org_id == p.org_id, M.PurchaseOrder.request_id == a.request_id
        )
    ):
        raise HTTPException(409, "A purchase order already exists for this request")
    _unique_po(db, p.org_id, body.number)
    q = db.get(M.Quotation, a.quotation_id)
    org = db.get(M.Organisation, p.org_id)
    items = {i.id: i for i in scoped(db, M.RequestItem, p.org_id, M.RequestItem.request_id == a.request_id)}
    vat = q.vat_rate if q.vat_rate is not None else org.vat_rate
    po = M.PurchaseOrder(
        org_id=p.org_id,
        number=body.number,
        supplier_id=q.supplier_id,
        request_id=a.request_id,
        currency=q.currency or org.base_currency,
        vat_rate=vat,
        order_date=date.today(),
        expected_date=body.expected_date,
    )
    db.add(po)
    db.flush()
    ex_vat = 1 / (1 + vat / 100) if q.prices_include_vat else Decimal(1)
    quoted = scoped(
        db, M.QuotationLine, p.org_id, M.QuotationLine.quotation_id == q.id, order=M.QuotationLine.line_no
    )
    chosen: dict[int, M.QuotationLine] = {}
    for ln in quoted:  # one line per requested item: the same one the comparison priced
        if (
            ln.request_item_id in items
            and ln.match_status in ("auto", "confirmed")
            and ln.unit_price is not None
        ):
            chosen.setdefault(ln.request_item_id, ln)
    # The approved total includes the header discount and delivery charge, so the order must too.
    all_priced = [
        (ln.quantity, ln.unit_price * (1 - ln.discount_pct / 100))
        for ln in quoted
        if ln.quantity is not None and ln.unit_price is not None
    ]
    goods = sum((qty * price for qty, price in all_priced), Decimal(0))
    ordered = sum(
        (items[i].quantity * ln.unit_price * (1 - ln.discount_pct / 100) for i, ln in chosen.items()),
        Decimal(0),
    )
    discount = q.discount * min(Decimal(1), ordered / goods) if goods else Decimal(0)
    factor = discount_factor([(Decimal(1), ordered)], discount)
    po.delivery_fee = ((q.delivery_fee or Decimal(0)) * ex_vat).quantize(Decimal("0.01"))
    for n, (item_id, ln) in enumerate(chosen.items(), 1):
        unit = (ln.unit_price * (1 - ln.discount_pct / 100) * factor * ex_vat).quantize(Decimal("0.0001"))
        db.add(
            M.PurchaseOrderLine(
                org_id=p.org_id,
                po_id=po.id,
                line_no=n,
                description=ln.description,
                quantity=items[item_id].quantity,
                unit_price=unit,
            )
        )
    audit(db, p.org_id, p.user.id, "purchase_order.created", po, approval_id=a.id)
    db.commit()
    return as_dict(po)


@router.post("/purchase-orders/{po_id}/receipts", status_code=201)
def create_receipt(
    po_id: int, body: ReceiptIn, p: Principal = Depends(finance), db: Session = Depends(get_db)
):
    po = get_or_404(db, M.PurchaseOrder, po_id, p.org_id)
    if db.scalar(
        select(M.GoodsReceipt.id).where(
            M.GoodsReceipt.org_id == p.org_id, M.GoodsReceipt.number == body.number
        )
    ):
        raise HTTPException(409, "That goods received note number already exists")
    for ln in body.lines:
        if get_or_404(db, M.PurchaseOrderLine, ln.po_line_id, p.org_id).po_id != po.id:
            raise HTTPException(422, "That line belongs to a different purchase order")
        if ln.rejected_quantity > ln.quantity:
            raise HTTPException(422, "Rejected quantity cannot exceed received quantity")
    grn = M.GoodsReceipt(org_id=p.org_id, po_id=po.id, number=body.number, received_date=body.received_date)
    db.add(grn)
    db.flush()
    db.add_all(M.GoodsReceiptLine(org_id=p.org_id, grn_id=grn.id, **ln.model_dump()) for ln in body.lines)
    audit(db, p.org_id, p.user.id, "goods_receipt.created", grn)
    db.commit()
    return as_dict(grn)


@router.get("/invoices")
def invoices(p: Principal = Depends(read), db: Session = Depends(get_db)):
    names = _suppliers(db, p.org_id)
    recs = insights.latest_reconciliations(db, p.org_id)
    numbers = {o.id: o.number for o in scoped(db, M.PurchaseOrder, p.org_id)}
    return [
        as_dict(
            i,
            supplier=names[i.supplier_id],
            po_number=numbers.get(i.po_id),
            lines=[as_dict(x) for x in scoped(db, M.InvoiceLine, p.org_id, M.InvoiceLine.invoice_id == i.id)],
            reconciliation=as_dict(recs[i.id]) if i.id in recs else None,
        )
        for i in scoped(db, M.Invoice, p.org_id, order=M.Invoice.id.desc())
    ]


@router.post("/invoices", status_code=201)
def create_invoice(body: InvoiceIn, p: Principal = Depends(finance), db: Session = Depends(get_db)):
    get_or_404(db, M.Supplier, body.supplier_id, p.org_id)
    if body.po_id:
        get_or_404(db, M.PurchaseOrder, body.po_id, p.org_id)
    inv = M.Invoice(org_id=p.org_id, **body.model_dump(exclude={"lines"}))
    db.add(inv)
    db.flush()
    ids = (
        match_po_lines(db, p.org_id, body.po_id, [x.description for x in body.lines])
        if body.po_id
        else [None] * len(body.lines)
    )
    db.add_all(
        M.InvoiceLine(org_id=p.org_id, invoice_id=inv.id, po_line_id=i, **ln.model_dump())
        for ln, i in zip(body.lines, ids, strict=True)
    )
    audit(db, p.org_id, p.user.id, "invoice.created", inv)
    db.commit()
    return as_dict(inv)


@router.post("/invoices/{invoice_id}/reconcile")
def run_reconciliation(invoice_id: int, p: Principal = Depends(finance), db: Session = Depends(get_db)):
    inv = get_or_404(db, M.Invoice, invoice_id, p.org_id)
    rec = reconcile(db, inv)
    audit(db, p.org_id, p.user.id, "invoice.reconciled", inv, status=rec.status, exposure=rec.exposure)
    db.commit()
    return as_dict(rec)


@router.post("/invoices/{invoice_id}/status")
def invoice_status(
    invoice_id: int, body: InvoiceStatus, p: Principal = Depends(finance), db: Session = Depends(get_db)
):
    """Records a human decision. Nothing here pays anything."""
    inv = get_or_404(db, M.Invoice, invoice_id, p.org_id)
    if body.status == "cleared":
        if not insights.latest_reconciliations(db, p.org_id).get(inv.id):
            raise HTTPException(409, "Reconcile the invoice before clearing it")
        if inv.po_id:
            db.scalar(select(M.PurchaseOrder.id).where(M.PurchaseOrder.id == inv.po_id).with_for_update())
        # Other invoices or deliveries may have changed since the last run.
        rec = reconcile(db, inv)
        if rec.status != "matched" and not (body.note or "").strip():
            db.commit()
            raise HTTPException(422, "Explain why an invoice with discrepancies is being cleared")
    inv.status = body.status
    audit(db, p.org_id, p.user.id, f"invoice.{body.status}", inv, note=body.note)
    db.commit()
    return as_dict(inv)


@router.get("/alerts")
def alerts(p: Principal = Depends(read), db: Session = Depends(get_db)):
    return [as_dict(a) for a in scoped(db, M.Alert, p.org_id, order=M.Alert.id.desc())]


@router.post("/alerts/scan")
def scan_alerts(p: Principal = Depends(read), db: Session = Depends(get_db)):
    found = risk.scan(db, p.org_id)
    db.commit()
    return [as_dict(a) for a in found]


@router.post("/alerts/{alert_id}/review")
def review_alert(
    alert_id: int, body: AlertReview, p: Principal = Depends(require("read")), db: Session = Depends(get_db)
):
    if not p.permissions & {"procure", "finance", "approve"}:
        raise HTTPException(403, "Your role cannot review alerts")
    a = get_or_404(db, M.Alert, alert_id, p.org_id)
    a.status, a.review_note, a.reviewed_by = body.status, body.note, p.user.id
    audit(db, p.org_id, p.user.id, f"alert.{body.status}", a)
    db.commit()
    return as_dict(a)


@router.get("/dashboard")
def dashboard(p: Principal = Depends(read), db: Session = Depends(get_db)):
    return insights.dashboard(db, p.org_id)


@router.get("/suppliers/{supplier_id}/profile")
def profile(supplier_id: int, p: Principal = Depends(read), db: Session = Depends(get_db)):
    return insights.supplier_profile(db, get_or_404(db, M.Supplier, supplier_id, p.org_id))


@router.post("/assistant")
def assistant(body: Question, p: Principal = Depends(read), db: Session = Depends(get_db)):
    return insights.ask(db, p.org_id, body.question)
