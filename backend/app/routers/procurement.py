"""Suppliers, requests, documents, quotations, comparison and approval."""

import hashlib
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import models as M
from ..common import as_dict, audit, get_or_404, scoped, storage
from ..comparison import compare, weights_for
from ..config import settings
from ..db import get_db
from ..documents import isolate, layout
from ..ingest import RECORD_PERMISSION, discard_drafts, process_queued, request_item_texts
from ..matching import best_matches, extract
from ..report import comparison_pdf
from ..scoring import DEFAULT_WEIGHTS
from ..security import Principal, require

router = APIRouter(prefix="/api")
read, procure, approve = require("read"), require("procure"), require("approve")
CURRENCY = r"^[A-Z]{3}$"


class SupplierIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    trn: str | None = Field(None, pattern=r"^(\d{15})?$")
    country: str | None = Field(None, pattern=r"^([A-Z]{2})?$")
    currency: str | None = Field(None, pattern=r"^([A-Z]{3})?$")
    notes: str | None = Field(None, max_length=2000)


class ContactIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: str | None = Field(None, max_length=254)
    phone: str | None = Field(None, max_length=50)


class ItemIn(BaseModel):
    description: str = Field(min_length=2, max_length=500)
    quantity: Decimal = Field(gt=0, le=10_000_000, decimal_places=3)
    specifications: str | None = Field(None, max_length=2000)


class RequestIn(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    needed_by: date | None = None
    min_warranty_months: int | None = Field(None, ge=0, le=600)
    max_delivery_days: int | None = Field(None, ge=1, le=3650)
    items: list[ItemIn] = Field(min_length=1, max_length=200)


class Weights(BaseModel):
    weights: dict[Literal["price", "compliance", "delivery", "warranty", "payment", "history"], Decimal]


class QuotationPatch(BaseModel):
    supplier_id: int | None = None
    reference: str | None = Field(None, max_length=100)
    issue_date: date | None = None
    valid_until: date | None = None
    currency: str | None = Field(None, pattern=CURRENCY)
    prices_include_vat: bool | None = None
    vat_rate: Decimal | None = Field(None, ge=0, le=100)
    discount: Decimal | None = Field(None, ge=0)
    delivery_fee: Decimal | None = Field(None, ge=0)
    delivery_days: int | None = Field(None, ge=0, le=3650)
    warranty_months: int | None = Field(None, ge=0, le=600)
    payment_terms: str | None = Field(None, max_length=300)


class LinePatch(BaseModel):
    description: str | None = Field(None, min_length=1, max_length=1000)
    quantity: Decimal | None = Field(None, gt=0)
    unit_price: Decimal | None = Field(None, ge=0)
    discount_pct: Decimal | None = Field(None, ge=0, le=100)
    request_item_id: int | None = None  # set = human-confirmed match, explicit null = not a match


class ApprovalIn(BaseModel):
    quotation_id: int
    justification: str | None = Field(None, max_length=2000)


class Decision(BaseModel):
    approve: bool
    comment: str | None = Field(None, max_length=2000)


class RateIn(BaseModel):
    currency: str = Field(pattern=CURRENCY)
    rate: Decimal = Field(gt=0, le=1_000_000)
    as_of: datetime
    source: str = Field(min_length=2, max_length=200)


# ---------------------------------------------------------------- suppliers


@router.get("/suppliers")
def suppliers(p: Principal = Depends(read), db: Session = Depends(get_db)):
    return [as_dict(s) for s in scoped(db, M.Supplier, p.org_id, order=M.Supplier.name)]


def _unique_supplier(db: Session, org_id: int, name: str, own_id: int | None = None):
    other = db.scalar(select(M.Supplier.id).where(M.Supplier.org_id == org_id, M.Supplier.name == name))
    if other and other != own_id:
        raise HTTPException(409, "A supplier with that name already exists")


@router.post("/suppliers", status_code=201)
def create_supplier(body: SupplierIn, p: Principal = Depends(procure), db: Session = Depends(get_db)):
    _unique_supplier(db, p.org_id, body.name)
    s = M.Supplier(org_id=p.org_id, **body.model_dump())
    db.add(s)
    db.flush()
    audit(db, p.org_id, p.user.id, "supplier.created", s)
    db.commit()
    return as_dict(s)


@router.put("/suppliers/{supplier_id}")
def update_supplier(
    supplier_id: int, body: SupplierIn, p: Principal = Depends(procure), db: Session = Depends(get_db)
):
    s = get_or_404(db, M.Supplier, supplier_id, p.org_id)
    _unique_supplier(db, p.org_id, body.name, s.id)
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    audit(db, p.org_id, p.user.id, "supplier.updated", s)
    db.commit()
    return as_dict(s)


@router.post("/suppliers/{supplier_id}/contacts", status_code=201)
def add_contact(
    supplier_id: int, body: ContactIn, p: Principal = Depends(procure), db: Session = Depends(get_db)
):
    get_or_404(db, M.Supplier, supplier_id, p.org_id)
    c = M.SupplierContact(org_id=p.org_id, supplier_id=supplier_id, **body.model_dump())
    db.add(c)
    db.commit()
    return as_dict(c)


# ---------------------------------------------------------------- requests


def _product(db: Session, org_id: int, item: ItemIn) -> int:
    """Requested items double as the product catalogue that price history hangs off."""
    name = item.description.strip()[:300]
    existing = db.scalar(select(M.Product).where(M.Product.org_id == org_id, M.Product.name == name))
    if existing:
        return existing.id
    product = M.Product(org_id=org_id, name=name)
    db.add(product)
    db.flush()
    specs = extract(f"{item.description} {item.specifications or ''}").specs
    db.add_all(
        M.ProductSpecification(org_id=org_id, product_id=product.id, key=k, value=str(v))
        for k, v in specs.items()
    )
    return product.id


@router.get("/requests")
def requests(p: Principal = Depends(read), db: Session = Depends(get_db)):
    quotes = scoped(db, M.Quotation, p.org_id)
    return [
        as_dict(r, quotations=sum(q.request_id == r.id for q in quotes))
        for r in scoped(db, M.ProcurementRequest, p.org_id, order=M.ProcurementRequest.id.desc())
    ]


@router.post("/requests", status_code=201)
def create_request(body: RequestIn, p: Principal = Depends(procure), db: Session = Depends(get_db)):
    r = M.ProcurementRequest(org_id=p.org_id, created_by=p.user.id, **body.model_dump(exclude={"items"}))
    db.add(r)
    db.flush()
    for item in body.items:
        db.add(
            M.RequestItem(
                org_id=p.org_id, request_id=r.id, product_id=_product(db, p.org_id, item), **item.model_dump()
            )
        )
    audit(db, p.org_id, p.user.id, "request.created", r)
    db.commit()
    return as_dict(r)


@router.get("/requests/{request_id}")
def request_detail(request_id: int, p: Principal = Depends(read), db: Session = Depends(get_db)):
    r = get_or_404(db, M.ProcurementRequest, request_id, p.org_id)
    names = {u.id: u.name for u in scoped(db, M.User, p.org_id)}
    return as_dict(
        r,
        items=[as_dict(i) for i in scoped(db, M.RequestItem, p.org_id, M.RequestItem.request_id == r.id)],
        documents=[as_dict(d) for d in scoped(db, M.Document, p.org_id, M.Document.request_id == r.id)],
        approvals=[
            as_dict(a, requested_by_name=names.get(a.requested_by), decided_by_name=names.get(a.decided_by))
            for a in scoped(db, M.Approval, p.org_id, M.Approval.request_id == r.id)
        ],
        weights={k: float(v) for k, v in weights_for(db, p.org_id, r.id).items()},
    )


def _save_weights(db: Session, p: Principal, request_id: int | None, body: Weights):
    if any(w < 0 or w > 1000 for w in body.weights.values()) or not sum(body.weights.values()):
        raise HTTPException(422, "Weights must be zero or more, and at least one above zero")
    where = (
        M.CriterionWeight.request_id.is_(None)
        if request_id is None
        else M.CriterionWeight.request_id == request_id
    )
    db.execute(delete(M.CriterionWeight).where(M.CriterionWeight.org_id == p.org_id, where))
    full = dict.fromkeys(DEFAULT_WEIGHTS, Decimal(0)) | body.weights
    db.add_all(
        M.CriterionWeight(org_id=p.org_id, request_id=request_id, key=k, weight=v) for k, v in full.items()
    )


@router.put("/requests/{request_id}/weights")
def request_weights(
    request_id: int, body: Weights, p: Principal = Depends(procure), db: Session = Depends(get_db)
):
    r = get_or_404(db, M.ProcurementRequest, request_id, p.org_id)
    _save_weights(db, p, r.id, body)
    audit(
        db,
        p.org_id,
        p.user.id,
        "request.weights_changed",
        r,
        weights={k: str(v) for k, v in body.weights.items()},
    )
    db.commit()
    return {k: float(v) for k, v in weights_for(db, p.org_id, r.id).items()}


@router.get("/weights")
def org_weights(p: Principal = Depends(read), db: Session = Depends(get_db)):
    return {k: float(v) for k, v in weights_for(db, p.org_id, None).items()}


@router.put("/weights")
def set_org_weights(body: Weights, p: Principal = Depends(require("admin")), db: Session = Depends(get_db)):
    _save_weights(db, p, None, body)
    audit(db, p.org_id, p.user.id, "organisation.weights_changed", db.get(M.Organisation, p.org_id))
    db.commit()
    return {k: float(v) for k, v in weights_for(db, p.org_id, None).items()}


@router.get("/exchange-rates")
def exchange_rates(p: Principal = Depends(read), db: Session = Depends(get_db)):
    return [as_dict(r) for r in scoped(db, M.ExchangeRate, p.org_id, order=M.ExchangeRate.as_of.desc())]


@router.post("/exchange-rates", status_code=201)
def add_rate(body: RateIn, p: Principal = Depends(procure), db: Session = Depends(get_db)):
    base = db.get(M.Organisation, p.org_id).base_currency
    rate = M.ExchangeRate(org_id=p.org_id, base=base, **body.model_dump())
    db.add(rate)
    db.flush()
    audit(db, p.org_id, p.user.id, "exchange_rate.recorded", rate, currency=body.currency, rate=body.rate)
    db.commit()
    return as_dict(rate)


# ---------------------------------------------------------------- documents

DocType = Literal["unknown", "quotation", "purchase_order", "grn", "invoice", "rfq", "requisition"]


@router.post("/documents", status_code=201)
def upload(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    request_id: int | None = Form(None),
    supplier_id: int | None = Form(None),
    doc_type: DocType = Form("unknown"),
    p: Principal = Depends(require("read")),
    db: Session = Depends(get_db),
):
    if not p.permissions & {"procure", "finance"}:
        raise HTTPException(403, "Your role cannot upload documents")
    if request_id is not None:
        get_or_404(db, M.ProcurementRequest, request_id, p.org_id)
    if supplier_id is not None:
        get_or_404(db, M.Supplier, supplier_id, p.org_id)
    limit = settings.max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File is larger than {settings.max_upload_mb} MB")
    if not data:
        raise HTTPException(422, "File is empty")
    name = (file.filename or "document").replace("\\", "/").rsplit("/", 1)[-1][-300:]
    try:
        mime = layout.sniff(data, name)
    except layout.DocumentError as e:
        raise HTTPException(415, str(e)) from None
    doc = M.Document(
        org_id=p.org_id,
        filename=name,
        mime=mime,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        storage_key=storage.save(p.org_id, data),
        doc_type=doc_type,
        status="processing",
        request_id=request_id,
        supplier_id=supplier_id,
        uploaded_by=p.user.id,
    )
    db.add(doc)
    db.flush()
    audit(db, p.org_id, p.user.id, "document.uploaded", doc, filename=name)
    db.commit()
    background.add_task(process_queued, doc.id, p.user.id)
    return as_dict(doc)


@router.get("/documents")
def documents(p: Principal = Depends(read), db: Session = Depends(get_db)):
    return [as_dict(d) for d in scoped(db, M.Document, p.org_id, order=M.Document.id.desc())]


@router.get("/documents/{doc_id}")
def document(doc_id: int, p: Principal = Depends(read), db: Session = Depends(get_db)):
    d = get_or_404(db, M.Document, doc_id, p.org_id)
    runs = scoped(db, M.ExtractionRun, p.org_id, M.ExtractionRun.document_id == d.id)
    run = runs[-1] if runs else None
    fields = scoped(db, M.ExtractedField, p.org_id, M.ExtractedField.run_id == run.id) if run else []
    sheet = run.rows if run and run.engine in ("openpyxl", "xlrd", "csv") else None
    return as_dict(
        d,
        engine=run.engine if run else None,
        extraction_runs=len(runs),
        fields=[as_dict(f) for f in fields],
        sheet=sheet,
    )


@router.get("/documents/{doc_id}/file")
def original(doc_id: int, p: Principal = Depends(read), db: Session = Depends(get_db)):
    d = get_or_404(db, M.Document, doc_id, p.org_id)
    return Response(
        storage.load(d.storage_key),
        media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(d.filename)}"},
    )


@router.get("/documents/{doc_id}/pages/{page}")
def page_image(doc_id: int, page: int, p: Principal = Depends(read), db: Session = Depends(get_db)):
    d = get_or_404(db, M.Document, doc_id, p.org_id)
    if not (d.mime == "application/pdf" or d.mime.startswith("image/")):
        raise HTTPException(404, "This document has no page images")
    try:
        # shortcut: scans are re-read on each view; cache the rendered page if viewing gets slow.
        data, mime = storage.load(d.storage_key), d.mime
        db.close()  # free the connection while waiting for the parser
        png = isolate.run(isolate.page_png, data, mime, page, interactive=True)
    except isolate.ParserBusy as e:
        raise HTTPException(503, str(e), headers={"Retry-After": "5"}) from None
    except layout.DocumentError as e:
        raise HTTPException(404, str(e)) from None
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


@router.post("/documents/{doc_id}/reprocess")
def reprocess(
    doc_id: int,
    background: BackgroundTasks,
    doc_type: DocType | None = None,
    supplier_id: int | None = None,
    p: Principal = Depends(read),
    db: Session = Depends(get_db),
):
    if not p.permissions & {"procure", "finance"}:
        raise HTTPException(403, "Your role cannot reprocess documents")
    d = get_or_404(db, M.Document, doc_id, p.org_id)
    # Check before changing anything: reprocessing drops quotation drafts and creates records.
    needed = {RECORD_PERMISSION.get(doc_type or d.doc_type)} - {None}
    if db.scalar(select(M.Quotation.id).where(M.Quotation.document_id == d.id)):
        needed.add("procure")
    if any(
        db.scalar(select(model.id).where(model.document_id == d.id))
        for model in (M.PurchaseOrder, M.GoodsReceipt, M.Invoice)
    ):
        needed.add("finance")
    if missing := needed - p.permissions:
        raise HTTPException(403, f"Reprocessing this document needs the '{min(missing)}' permission")
    if supplier_id is not None:
        get_or_404(db, M.Supplier, supplier_id, p.org_id)
        d.supplier_id = supplier_id
    if doc_type:
        d.doc_type = doc_type
    discard_drafts(db, d)
    d.status, d.error = "processing", None
    audit(db, p.org_id, p.user.id, "document.reprocessed", d)
    db.commit()
    background.add_task(process_queued, d.id, p.user.id)
    return as_dict(d)


# ---------------------------------------------------------------- quotations


@router.get("/quotations")
def quotations(p: Principal = Depends(read), db: Session = Depends(get_db)):
    names = {s.id: s.name for s in scoped(db, M.Supplier, p.org_id)}
    titles = {r.id: r.title for r in scoped(db, M.ProcurementRequest, p.org_id)}
    return [
        as_dict(q, supplier=names[q.supplier_id], request=titles[q.request_id])
        for q in scoped(db, M.Quotation, p.org_id, order=M.Quotation.id.desc())
    ]


def lock_request(db: Session, request_id: int) -> M.ProcurementRequest:
    """Serialises approval, edits and order creation for one request until commit."""
    return db.scalar(
        select(M.ProcurementRequest)
        .where(M.ProcurementRequest.id == request_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _editable(db: Session, p: Principal, quotation_id: int) -> M.Quotation:
    q = get_or_404(db, M.Quotation, quotation_id, p.org_id)
    lock_request(db, q.request_id)
    if db.scalar(
        select(M.Approval.id).where(M.Approval.quotation_id == q.id, M.Approval.status != "rejected")
    ):
        raise HTTPException(409, "This quotation is under or past approval and can no longer be edited")
    return q


@router.patch("/quotations/{quotation_id}")
def correct_quotation(
    quotation_id: int, body: QuotationPatch, p: Principal = Depends(procure), db: Session = Depends(get_db)
):
    q = _editable(db, p, quotation_id)
    changes = body.model_dump(exclude_unset=True)
    for key in ("supplier_id", "discount", "prices_include_vat"):
        if key in changes and changes[key] is None:
            raise HTTPException(422, f"{key} cannot be empty")
    if "supplier_id" in changes:
        get_or_404(db, M.Supplier, changes["supplier_id"], p.org_id)
    before = {k: str(getattr(q, k)) for k in changes}
    for k, v in changes.items():
        setattr(q, k, v)
    q.reviewed = True
    audit(
        db,
        p.org_id,
        p.user.id,
        "quotation.corrected",
        q,
        before=before,
        after={k: str(v) for k, v in changes.items()},
    )
    db.commit()
    return as_dict(q)


@router.patch("/quotation-lines/{line_id}")
def correct_line(
    line_id: int, body: LinePatch, p: Principal = Depends(procure), db: Session = Depends(get_db)
):
    line = get_or_404(db, M.QuotationLine, line_id, p.org_id)
    q = _editable(db, p, line.quotation_id)
    changes = body.model_dump(exclude_unset=True)
    for key in ("description", "discount_pct"):
        if key in changes and changes[key] is None:
            raise HTTPException(422, f"{key} cannot be empty")
    before = {k: str(getattr(line, k)) for k in changes}
    if "request_item_id" in changes:
        item_id = changes["request_item_id"]
        if (
            item_id is not None
            and get_or_404(db, M.RequestItem, item_id, p.org_id).request_id != q.request_id
        ):
            raise HTTPException(422, "That item belongs to a different request")
        line.match_status = "confirmed" if item_id else "unmatched"
    for k, v in changes.items():
        setattr(line, k, v)
    if "description" in changes and "request_item_id" not in changes:
        items = scoped(db, M.RequestItem, p.org_id, M.RequestItem.request_id == q.request_id)
        org = db.get(M.Organisation, p.org_id)
        [(line.request_item_id, line.match_score, line.match_status)] = best_matches(
            request_item_texts(items), [line.description], float(org.match_auto), float(org.match_review)
        )
    q.reviewed = True
    audit(
        db,
        p.org_id,
        p.user.id,
        "quotation_line.corrected",
        line,
        before=before,
        after={k: str(v) for k, v in changes.items()},
    )
    db.commit()
    return as_dict(line)


class LineIn(BaseModel):
    description: str = Field(min_length=1, max_length=1000)
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)


@router.post("/quotations/{quotation_id}/lines", status_code=201)
def add_line(quotation_id: int, body: LineIn, p: Principal = Depends(procure), db: Session = Depends(get_db)):
    """For a line that extraction missed."""
    q = _editable(db, p, quotation_id)
    items = scoped(db, M.RequestItem, p.org_id, M.RequestItem.request_id == q.request_id)
    org = db.get(M.Organisation, p.org_id)
    [(item, score, status)] = best_matches(
        request_item_texts(items), [body.description], float(org.match_auto), float(org.match_review)
    )
    existing = scoped(db, M.QuotationLine, p.org_id, M.QuotationLine.quotation_id == q.id)
    line = M.QuotationLine(
        org_id=p.org_id,
        quotation_id=q.id,
        line_no=max((x.line_no for x in existing), default=0) + 1,
        request_item_id=item,
        match_score=score,
        match_status=status,
        **body.model_dump(),
    )
    db.add(line)
    db.flush()
    audit(db, p.org_id, p.user.id, "quotation_line.added", line)
    db.commit()
    return as_dict(line)


# ---------------------------------------------------------------- comparison and approval


@router.get("/requests/{request_id}/comparison")
def comparison(request_id: int, p: Principal = Depends(read), db: Session = Depends(get_db)):
    r = get_or_404(db, M.ProcurementRequest, request_id, p.org_id)
    return compare(db, p.org_id, r)


@router.get("/requests/{request_id}/report.pdf")
def report(request_id: int, p: Principal = Depends(read), db: Session = Depends(get_db)):
    r = get_or_404(db, M.ProcurementRequest, request_id, p.org_id)
    result = compare(db, p.org_id, r)
    snapshot = M.Evaluation(org_id=p.org_id, request_id=r.id, created_by=p.user.id, result=_jsonable(result))
    db.add(snapshot)
    db.flush()
    audit(db, p.org_id, p.user.id, "report.generated", snapshot)
    pdf = comparison_pdf(result, db.get(M.Organisation, p.org_id).name, p.user.name)
    db.commit()
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="comparison-{r.id}.pdf"'},
    )


def _jsonable(value):
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_jsonable(v) for v in value]
    if isinstance(value, (Decimal, date)):
        return str(value)
    return value


@router.post("/requests/{request_id}/approvals", status_code=201)
def request_approval(
    request_id: int, body: ApprovalIn, p: Principal = Depends(procure), db: Session = Depends(get_db)
):
    get_or_404(db, M.ProcurementRequest, request_id, p.org_id)
    r = lock_request(db, request_id)
    if r.status != "open":
        raise HTTPException(409, "This request is not open for approval")
    result = compare(db, p.org_id, r)
    chosen = next((s for s in result["suppliers"] if s["quotation_id"] == body.quotation_id), None)
    if not chosen:
        raise HTTPException(404, "Quotation not found on this request")
    if (chosen["rank"] != 1 or chosen["blockers"]) and not (body.justification or "").strip():
        raise HTTPException(422, "Give a justification: this is not the recommended quotation")
    a = M.Approval(
        org_id=p.org_id,
        request_id=r.id,
        quotation_id=body.quotation_id,
        justification=body.justification,
        requested_by=p.user.id,
    )
    r.status = "awaiting_approval"
    db.add(a)
    db.flush()
    db.add(M.Evaluation(org_id=p.org_id, request_id=r.id, created_by=p.user.id, result=_jsonable(result)))
    audit(db, p.org_id, p.user.id, "approval.requested", a, quotation_id=body.quotation_id)
    db.commit()
    return as_dict(a)


@router.post("/approvals/{approval_id}/decision")
def decide(approval_id: int, body: Decision, p: Principal = Depends(approve), db: Session = Depends(get_db)):
    a = get_or_404(db, M.Approval, approval_id, p.org_id)
    lock_request(db, a.request_id)
    db.refresh(a)
    if a.status != "pending":
        raise HTTPException(409, "This approval has already been decided")
    if a.requested_by == p.user.id:
        raise HTTPException(403, "Someone other than the requester must decide this approval")
    a.status = "approved" if body.approve else "rejected"
    a.decided_by, a.comment, a.decided_at = p.user.id, body.comment, datetime.now(UTC)
    db.get(M.ProcurementRequest, a.request_id).status = "approved" if body.approve else "open"
    audit(db, p.org_id, p.user.id, f"approval.{a.status}", a)
    db.commit()
    return as_dict(a)
