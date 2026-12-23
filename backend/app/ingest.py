"""Turn a stored document into draft procurement records. Drafts are for human review."""

import logging
import re
from datetime import date
from decimal import Decimal

import anyio
from rapidfuzz import fuzz, utils
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import models as M
from .common import audit, scoped, storage
from .config import settings
from .costing import discount_factor
from .db import SessionLocal
from .documents import isolate, layout, parse
from .matching import best_matches
from .security import permissions_of

log = logging.getLogger("procurevision.ingest")
_queue = anyio.CapacityLimiter(settings.parse_workers)


class Incomplete(ValueError):
    """Extraction worked but a record cannot be created; the message says what is missing."""


def D(found, default=None):
    return Decimal(found.value) if found else default


def V(found, default=None):
    return found.value if found else default


async def process_queued(document_id: int, actor_id: int) -> None:
    """Waits for its turn without occupying one of the threads that serve requests."""
    await anyio.to_thread.run_sync(process, document_id, actor_id, limiter=_queue)


def process(document_id: int, actor_id: int) -> None:
    with SessionLocal() as db:
        doc = db.get(M.Document, document_id)
        try:
            data, mime = storage.load(doc.storage_key), doc.mime
            db.commit()  # parsing can take minutes: do not hold a database connection meanwhile
            rows, pages, engine, parsed = isolate.run(isolate.read_and_parse, data, mime)
            if doc.doc_type == "unknown":
                doc.doc_type = parsed.doc_type
            doc.page_count = pages
            run = M.ExtractionRun(
                org_id=doc.org_id,
                document_id=doc.id,
                engine=engine,
                text="\n".join(r.text for r in rows)[:200_000],
                rows=layout.to_json(rows),
            )
            db.add(run)
            db.flush()
            found = [(None, k, v) for k, v in parsed.fields.items()]
            found += [(n, k, v) for n, line in enumerate(parsed.lines, 1) for k, v in line.items()]
            for line_no, name, f in found:
                c = f.cell
                db.add(
                    M.ExtractedField(
                        org_id=doc.org_id,
                        run_id=run.id,
                        name=name,
                        line_no=line_no,
                        raw=f.raw,
                        value=f.value,
                        confidence=f.confidence,
                        page=f.page,
                        cell=c.ref,
                        bbox=None if c.ref else [c.x0, c.y0, c.x1, c.y1],
                    )
                )
            doc.status, doc.error = "processed", None
            if not rows:
                doc.status, doc.error = "failed", "No readable text was found"
            db.commit()
        except Exception as e:
            db.rollback()
            doc = db.get(M.Document, document_id)
            doc.status = "failed"
            doc.error = str(e) if isinstance(e, layout.DocumentError) else "Processing failed"
            log.warning("document %s failed: %s", document_id, type(e).__name__)
            db.commit()
            return
        try:
            _materialise(db, doc, parsed, actor_id)
            db.commit()
        except Incomplete as e:
            db.rollback()
            db.get(M.Document, document_id).error = str(e)
            db.commit()
        except Exception:
            db.rollback()
            log.exception("could not create records from document %s", document_id)
            db.get(M.Document, document_id).error = "Could not create a record from the extracted values"
            db.commit()


def _supplier(db: Session, doc: M.Document, parsed: parse.Parsed) -> M.Supplier:
    f = parsed.fields
    if doc.supplier_id:
        return db.get(M.Supplier, doc.supplier_id)
    name = V(f.get("supplier_name"))
    if not name:
        raise Incomplete("The supplier name could not be read. Choose the supplier and reprocess.")
    name = name[:200]
    for s in scoped(db, M.Supplier, doc.org_id):
        if fuzz.ratio(s.name, name, processor=utils.default_process) >= 92:
            doc.supplier_id = s.id
            return s
    s = M.Supplier(org_id=doc.org_id, name=name, trn=V(f.get("trn")), currency=V(f.get("currency")))
    db.add(s)
    db.flush()
    if email := V(f.get("supplier_email")):
        db.add(
            M.SupplierContact(
                org_id=doc.org_id, supplier_id=s.id, name=name, email=email, phone=V(f.get("supplier_phone"))
            )
        )
    doc.supplier_id = s.id
    return s


# Creating a record from a file needs the same permission as typing it in.
RECORD_PERMISSION = {
    "quotation": "procure",
    "purchase_order": "finance",
    "grn": "finance",
    "invoice": "finance",
}


def _materialise(db: Session, doc: M.Document, parsed: parse.Parsed, actor_id: int) -> None:
    make = {
        "quotation": _quotation,
        "purchase_order": _purchase_order,
        "grn": _goods_receipt,
        "invoice": _invoice,
    }.get(doc.doc_type)
    if make is None:
        return  # requisitions and RFQs are kept as reference documents
    needed = RECORD_PERMISSION[doc.doc_type]
    if needed not in permissions_of(db, db.get(M.User, actor_id).role_id):
        raise Incomplete(
            f"Read and stored. A user with the '{needed}' permission must reprocess it to create the record."
        )
    if not parsed.lines:
        raise Incomplete("No line items table was detected. Enter the lines manually or reprocess.")
    _check_ranges(parsed)
    make(db, doc, parsed, actor_id)


def _check_ranges(parsed: parse.Parsed) -> None:
    """The same limits the API applies to typed values."""
    for n, line in enumerate(parsed.lines, 1):
        value = {
            k: Decimal(f.value) for k, f in line.items() if k not in ("description", "sku", "sno", "uom")
        }
        received = value.get("received", value.get("quantity", Decimal(0)))
        if (
            value.get("quantity", Decimal(1)) < 0
            or (value.get("quantity") == 0 and "received" not in value)
            or value.get("unit_price", Decimal(0)) < 0
            or received < 0
            or not 0 <= value.get("discount_pct", Decimal(0)) <= 100
            or not 0 <= value.get("rejected", Decimal(0)) <= received
        ):
            raise Incomplete(
                f"Line {n} has an impossible quantity, price or discount. Check the original "
                "and enter the record manually."
            )


def request_item_texts(items: list[M.RequestItem]) -> list[tuple[int, str]]:
    return [(i.id, f"{i.description} {i.specifications or ''}".strip()) for i in items]


def _desc(line: dict) -> str:
    return line["description"].value[:1000]


def _quotation(db: Session, doc: M.Document, parsed: parse.Parsed, actor_id: int) -> None:
    if not doc.request_id:
        raise Incomplete("Upload quotations from a procurement request so they can be compared.")
    if db.scalar(select(M.Quotation.id).where(M.Quotation.document_id == doc.id)):
        return
    f = parsed.fields
    supplier = _supplier(db, doc, parsed)
    org = db.get(M.Organisation, doc.org_id)
    day = lambda k: date.fromisoformat(f[k].value) if k in f else None
    q = M.Quotation(
        org_id=doc.org_id,
        request_id=doc.request_id,
        supplier_id=supplier.id,
        document_id=doc.id,
        reference=V(f.get("reference")),
        issue_date=day("issue_date"),
        valid_until=day("valid_until"),
        currency=V(f.get("currency")),
        prices_include_vat="prices_include_vat" in f,
        vat_rate=D(f.get("vat_rate")),
        discount=D(f.get("discount"), Decimal(0)),
        delivery_fee=D(f.get("delivery_fee")),
        stated_subtotal=D(f.get("subtotal")),
        stated_vat=D(f.get("vat")),
        stated_total=D(f.get("total")),
        delivery_days=int(f["delivery_days"].value) if "delivery_days" in f else None,
        warranty_months=int(f["warranty_months"].value) if "warranty_months" in f else None,
        payment_terms=(V(f.get("payment_terms")) or "")[:300] or None,
        delivery_terms=(V(f.get("delivery_terms")) or "")[:300] or None,
    )
    db.add(q)
    db.flush()
    items = scoped(db, M.RequestItem, doc.org_id, M.RequestItem.request_id == doc.request_id)
    matches = best_matches(
        request_item_texts(items),
        [_desc(ln) for ln in parsed.lines],
        float(org.match_auto),
        float(org.match_review),
    )
    for n, (line, (item_id, score, status)) in enumerate(zip(parsed.lines, matches, strict=True), 1):
        db.add(
            M.QuotationLine(
                org_id=doc.org_id,
                quotation_id=q.id,
                line_no=n,
                description=_desc(line),
                sku=V(line.get("sku")),
                quantity=D(line.get("quantity")),
                unit_price=D(line.get("unit_price")),
                discount_pct=D(line.get("discount_pct"), Decimal(0)),
                stated_amount=D(line.get("amount")),
                request_item_id=item_id,
                match_score=score,
                match_status=status,
            )
        )
    audit(db, doc.org_id, actor_id, "quotation.extracted", q, document_id=doc.id)


def match_po_lines(db: Session, org_id: int, po_id: int, descriptions: list[str]) -> list[int | None]:
    """Only confident matches link a delivery or invoice line to an order line."""
    lines = scoped(db, M.PurchaseOrderLine, org_id, M.PurchaseOrderLine.po_id == po_id)
    matches = best_matches([(ln.id, ln.description) for ln in lines], descriptions, 0.8, 0.5)
    exact = {ln.description.strip().lower(): ln.id for ln in lines}
    return [
        exact.get(d.strip().lower()) or (item if status == "auto" else None)
        for d, (item, _, status) in zip(descriptions, matches, strict=True)
    ]


def find_po(db: Session, org_id: int, number: str | None) -> M.PurchaseOrder | None:
    if not number:
        return None
    key = re.sub(r"\W", "", number).lower()
    return next(
        (p for p in scoped(db, M.PurchaseOrder, org_id) if re.sub(r"\W", "", p.number).lower() == key), None
    )


def _require(parsed: parse.Parsed, *names: str) -> None:
    for line in parsed.lines:
        missing = [n for n in names if n not in line]
        if missing:
            raise Incomplete(f"A line is missing {', '.join(missing)}. Enter the record manually.")


def _purchase_order(db: Session, doc: M.Document, parsed: parse.Parsed, actor_id: int) -> None:
    f = parsed.fields
    number = V(f.get("reference")) or V(f.get("po_reference"))
    if not number:
        raise Incomplete("The purchase order number could not be read.")
    if find_po(db, doc.org_id, number):
        raise Incomplete(f"Purchase order {number} already exists.")
    _require(parsed, "quantity", "unit_price")
    supplier = _supplier(db, doc, parsed)
    org = db.get(M.Organisation, doc.org_id)
    po = M.PurchaseOrder(
        org_id=doc.org_id,
        number=number,
        supplier_id=supplier.id,
        document_id=doc.id,
        request_id=doc.request_id,
        currency=V(f.get("currency"), org.base_currency),
        vat_rate=D(f.get("vat_rate"), org.vat_rate),
        order_date=date.fromisoformat(f["issue_date"].value) if "issue_date" in f else None,
        delivery_fee=D(f.get("delivery_fee"), Decimal(0)),
    )
    db.add(po)
    db.flush()
    factor = discount_factor(
        [(D(ln["quantity"]), D(ln["unit_price"])) for ln in parsed.lines], D(f.get("discount"), Decimal(0))
    )  # order prices are stored net of the header discount
    for n, line in enumerate(parsed.lines, 1):
        db.add(
            M.PurchaseOrderLine(
                org_id=doc.org_id,
                po_id=po.id,
                line_no=n,
                description=_desc(line),
                quantity=D(line["quantity"]),
                unit_price=(D(line["unit_price"]) * factor).quantize(Decimal("0.0001")),
            )
        )
    audit(db, doc.org_id, actor_id, "purchase_order.extracted", po, document_id=doc.id)


def _goods_receipt(db: Session, doc: M.Document, parsed: parse.Parsed, actor_id: int) -> None:
    f = parsed.fields
    po = find_po(db, doc.org_id, V(f.get("po_reference")))
    if not po:
        raise Incomplete("The delivery note does not reference a known purchase order.")
    number = V(f.get("reference"))
    if not number:
        raise Incomplete("The goods received note number could not be read.")
    if db.scalar(
        select(M.GoodsReceipt.id).where(M.GoodsReceipt.org_id == doc.org_id, M.GoodsReceipt.number == number)
    ):
        raise Incomplete(f"Goods received note {number} already exists.")
    qty_key = "received" if all("received" in ln for ln in parsed.lines) else "quantity"
    _require(parsed, qty_key)
    ids = match_po_lines(db, doc.org_id, po.id, [_desc(ln) for ln in parsed.lines])
    if None in ids:
        raise Incomplete(
            "A delivered item does not match any line of the purchase order. Record it manually."
        )
    if "issue_date" not in f:
        raise Incomplete("The receipt date could not be read.")
    grn = M.GoodsReceipt(
        org_id=doc.org_id,
        number=number,
        po_id=po.id,
        document_id=doc.id,
        received_date=date.fromisoformat(f["issue_date"].value),
    )
    db.add(grn)
    db.flush()
    for line, po_line_id in zip(parsed.lines, ids, strict=True):
        db.add(
            M.GoodsReceiptLine(
                org_id=doc.org_id,
                grn_id=grn.id,
                po_line_id=po_line_id,
                quantity=D(line[qty_key]),
                rejected_quantity=D(line.get("rejected"), Decimal(0)),
            )
        )
    audit(db, doc.org_id, actor_id, "goods_receipt.extracted", grn, document_id=doc.id)


def _invoice(db: Session, doc: M.Document, parsed: parse.Parsed, actor_id: int) -> None:
    f = parsed.fields
    number = V(f.get("reference"))
    if not number:
        raise Incomplete("The invoice number could not be read.")
    if db.scalar(select(M.Invoice.id).where(M.Invoice.document_id == doc.id)):
        return
    _require(parsed, "quantity", "unit_price")
    supplier = _supplier(db, doc, parsed)
    po = find_po(db, doc.org_id, V(f.get("po_reference")))
    org = db.get(M.Organisation, doc.org_id)
    inv = M.Invoice(
        org_id=doc.org_id,
        number=number,
        supplier_id=supplier.id,
        po_id=po.id if po else None,
        document_id=doc.id,
        currency=V(f.get("currency"), org.base_currency),
        invoice_date=date.fromisoformat(f["issue_date"].value) if "issue_date" in f else None,
        stated_vat=D(f.get("vat")),
        stated_total=D(f.get("total")),
        discount=D(f.get("discount"), Decimal(0)),
        delivery_fee=D(f.get("delivery_fee"), Decimal(0)),
    )
    db.add(inv)
    db.flush()
    descriptions = [_desc(ln) for ln in parsed.lines]
    ids = match_po_lines(db, doc.org_id, po.id, descriptions) if po else [None] * len(descriptions)
    for line, po_line_id in zip(parsed.lines, ids, strict=True):
        db.add(
            M.InvoiceLine(
                org_id=doc.org_id,
                invoice_id=inv.id,
                po_line_id=po_line_id,
                description=_desc(line),
                quantity=D(line["quantity"]),
                unit_price=D(line["unit_price"]),
            )
        )
    audit(db, doc.org_id, actor_id, "invoice.extracted", inv, document_id=doc.id)


def discard_drafts(db: Session, doc: M.Document) -> None:
    """Before reprocessing: drop unreviewed quotation drafts made from this document."""
    for q in scoped(
        db, M.Quotation, doc.org_id, M.Quotation.document_id == doc.id, M.Quotation.reviewed.is_(False)
    ):
        if db.scalar(select(M.Approval.id).where(M.Approval.quotation_id == q.id)):
            continue
        db.execute(delete(M.QuotationLine).where(M.QuotationLine.quotation_id == q.id))
        db.delete(q)
