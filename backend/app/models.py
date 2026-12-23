"""Relational schema.

Tenant rule: every tenant table has org_id and UNIQUE(org_id, id); every reference between
tenant tables is a composite (org_id, x_id) foreign key, so a row cannot point into another
organisation even if application code is wrong.
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base

Money = Numeric(18, 4)
Qty = Numeric(14, 3)
Rate = Numeric(18, 8)


def now_col() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class Organisation(Base):
    __tablename__ = "organisations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    base_currency: Mapped[str] = mapped_column(String(3), default="AED")
    vat_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal(5))
    compare_incl_vat: Mapped[bool] = mapped_column(default=False)
    trn: Mapped[str | None] = mapped_column(String(30))
    match_auto: Mapped[Decimal] = mapped_column(Numeric(4, 3), default=Decimal("0.80"))
    match_review: Mapped[Decimal] = mapped_column(Numeric(4, 3), default=Decimal("0.50"))
    price_tolerance_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal(1))
    qty_tolerance_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal(0))
    max_advance_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal(30))
    created_at: Mapped[datetime] = now_col()


class Tenant:
    """Mixin for tenant-owned tables."""

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organisations.id"), index=True)
    created_at: Mapped[datetime] = now_col()


def tenant_args(*refs: tuple[str, str], extra: tuple = ()) -> tuple:
    """refs: (column, table) pairs that must stay inside the same organisation."""
    return (
        UniqueConstraint("org_id", "id"),
        *(ForeignKeyConstraint(["org_id", col], [f"{t}.org_id", f"{t}.id"]) for col, t in refs),
        *extra,
    )


class Role(Tenant, Base):
    __tablename__ = "roles"
    name: Mapped[str] = mapped_column(String(50))
    __table_args__ = tenant_args(extra=(UniqueConstraint("org_id", "name"),))


class RolePermission(Base):
    __tablename__ = "role_permissions"
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission: Mapped[str] = mapped_column(String(50), primary_key=True)


class User(Tenant, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(200))
    role_id: Mapped[int] = mapped_column()
    active: Mapped[bool] = mapped_column(default=True)
    __table_args__ = tenant_args(("role_id", "roles"))


class Supplier(Tenant, Base):
    __tablename__ = "suppliers"
    name: Mapped[str] = mapped_column(String(200))
    trn: Mapped[str | None] = mapped_column(String(30))
    country: Mapped[str | None] = mapped_column(String(2))
    currency: Mapped[str | None] = mapped_column(String(3))
    notes: Mapped[str | None] = mapped_column(Text)
    __table_args__ = tenant_args(extra=(UniqueConstraint("org_id", "name"),))


class SupplierContact(Tenant, Base):
    __tablename__ = "supplier_contacts"
    supplier_id: Mapped[int] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(50))
    __table_args__ = tenant_args(("supplier_id", "suppliers"))


class Product(Tenant, Base):
    __tablename__ = "products"
    name: Mapped[str] = mapped_column(String(300))
    sku: Mapped[str | None] = mapped_column(String(100))
    __table_args__ = tenant_args(extra=(UniqueConstraint("org_id", "name"),))


class ProductSpecification(Tenant, Base):
    __tablename__ = "product_specifications"
    product_id: Mapped[int] = mapped_column(index=True)
    key: Mapped[str] = mapped_column(String(50))
    value: Mapped[str] = mapped_column(String(200))
    __table_args__ = tenant_args(("product_id", "products"), extra=(UniqueConstraint("product_id", "key"),))


class ProcurementRequest(Tenant, Base):
    __tablename__ = "procurement_requests"
    title: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(30), default="open")  # open|awaiting_approval|approved|closed
    needed_by: Mapped[date | None] = mapped_column(Date)
    min_warranty_months: Mapped[int | None] = mapped_column(Integer)
    max_delivery_days: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[int] = mapped_column()
    __table_args__ = tenant_args(("created_by", "users"))


class RequestItem(Tenant, Base):
    __tablename__ = "request_items"
    request_id: Mapped[int] = mapped_column(index=True)
    product_id: Mapped[int | None] = mapped_column()
    description: Mapped[str] = mapped_column(String(500))
    quantity: Mapped[Decimal] = mapped_column(Qty)
    specifications: Mapped[str | None] = mapped_column(Text)  # free text, parsed for comparison
    __table_args__ = tenant_args(
        ("request_id", "procurement_requests"),
        ("product_id", "products"),
        extra=(CheckConstraint("quantity > 0", name="qty_positive"),),
    )


class CriterionWeight(Tenant, Base):
    """Evaluation weights. request_id NULL = organisation default."""

    __tablename__ = "evaluation_criteria"
    request_id: Mapped[int | None] = mapped_column(index=True)
    key: Mapped[str] = mapped_column(String(30))
    weight: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    __table_args__ = tenant_args(
        ("request_id", "procurement_requests"),
        extra=(
            UniqueConstraint("org_id", "request_id", "key", postgresql_nulls_not_distinct=True),
            CheckConstraint("weight >= 0", name="weight_positive"),
        ),
    )


class ExchangeRate(Tenant, Base):
    __tablename__ = "exchange_rates"
    currency: Mapped[str] = mapped_column(String(3))
    base: Mapped[str] = mapped_column(String(3))
    rate: Mapped[Decimal] = mapped_column(Rate)  # 1 currency = rate base
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(200))
    __table_args__ = tenant_args(extra=(CheckConstraint("rate > 0", name="rate_positive"),))


class Document(Tenant, Base):
    __tablename__ = "documents"
    filename: Mapped[str] = mapped_column(String(300))
    mime: Mapped[str] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    storage_key: Mapped[str] = mapped_column(String(200))
    doc_type: Mapped[str] = mapped_column(String(30), default="unknown")
    status: Mapped[str] = mapped_column(
        String(20), default="uploaded"
    )  # uploaded|processing|processed|failed
    error: Mapped[str | None] = mapped_column(String(500))
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    request_id: Mapped[int | None] = mapped_column(index=True)
    supplier_id: Mapped[int | None] = mapped_column()
    uploaded_by: Mapped[int] = mapped_column()
    __table_args__ = tenant_args(
        ("request_id", "procurement_requests"), ("supplier_id", "suppliers"), ("uploaded_by", "users")
    )


class ExtractionRun(Tenant, Base):
    __tablename__ = "extraction_runs"
    document_id: Mapped[int] = mapped_column(index=True)
    engine: Mapped[str] = mapped_column(String(100))
    text: Mapped[str] = mapped_column(Text, default="")
    rows: Mapped[list] = mapped_column(JSON, default=list)  # layout snapshot for the source viewer
    __table_args__ = tenant_args(("document_id", "documents"))


class ExtractedField(Tenant, Base):
    __tablename__ = "extracted_fields"
    run_id: Mapped[int] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String(50))
    line_no: Mapped[int | None] = mapped_column(Integer)  # NULL = header field
    raw: Mapped[str] = mapped_column(Text)
    value: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column()
    page: Mapped[int | None] = mapped_column(Integer)
    bbox: Mapped[list | None] = mapped_column(JSON)  # [x0,y0,x1,y1] as page fractions
    cell: Mapped[str | None] = mapped_column(String(30))  # spreadsheet reference
    __table_args__ = tenant_args(("run_id", "extraction_runs"))


class Quotation(Tenant, Base):
    __tablename__ = "supplier_quotations"
    request_id: Mapped[int] = mapped_column(index=True)
    supplier_id: Mapped[int] = mapped_column(index=True)
    document_id: Mapped[int | None] = mapped_column()
    reference: Mapped[str | None] = mapped_column(String(100))
    issue_date: Mapped[date | None] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)
    currency: Mapped[str | None] = mapped_column(String(3))
    prices_include_vat: Mapped[bool] = mapped_column(default=False)
    vat_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    discount: Mapped[Decimal] = mapped_column(Money, default=Decimal(0))
    delivery_fee: Mapped[Decimal | None] = mapped_column(Money)
    stated_subtotal: Mapped[Decimal | None] = mapped_column(Money)
    stated_vat: Mapped[Decimal | None] = mapped_column(Money)
    stated_total: Mapped[Decimal | None] = mapped_column(Money)
    delivery_days: Mapped[int | None] = mapped_column(Integer)
    warranty_months: Mapped[int | None] = mapped_column(Integer)
    payment_terms: Mapped[str | None] = mapped_column(String(300))
    delivery_terms: Mapped[str | None] = mapped_column(String(300))
    reviewed: Mapped[bool] = mapped_column(default=False)
    __table_args__ = tenant_args(
        ("request_id", "procurement_requests"), ("supplier_id", "suppliers"), ("document_id", "documents")
    )


class QuotationLine(Tenant, Base):
    __tablename__ = "quotation_lines"
    quotation_id: Mapped[int] = mapped_column(index=True)
    line_no: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(String(1000))
    sku: Mapped[str | None] = mapped_column(String(100))
    quantity: Mapped[Decimal | None] = mapped_column(Qty)
    unit_price: Mapped[Decimal | None] = mapped_column(Money)
    discount_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal(0))
    stated_amount: Mapped[Decimal | None] = mapped_column(Money)
    request_item_id: Mapped[int | None] = mapped_column()
    match_score: Mapped[float | None] = mapped_column()
    match_status: Mapped[str] = mapped_column(
        String(20), default="unmatched"
    )  # auto|review|confirmed|unmatched
    __table_args__ = tenant_args(
        ("quotation_id", "supplier_quotations"),
        ("request_item_id", "request_items"),
        extra=(
            CheckConstraint("quantity > 0", name="qty_positive"),
            CheckConstraint("unit_price >= 0", name="price_not_negative"),
            CheckConstraint("discount_pct between 0 and 100", name="discount_range"),
        ),
    )


class Evaluation(Tenant, Base):
    """Immutable snapshot of one comparison run."""

    __tablename__ = "supplier_evaluations"
    request_id: Mapped[int] = mapped_column(index=True)
    created_by: Mapped[int] = mapped_column()
    result: Mapped[dict] = mapped_column(JSON)
    __table_args__ = tenant_args(("request_id", "procurement_requests"), ("created_by", "users"))


class Approval(Tenant, Base):
    __tablename__ = "approvals"
    request_id: Mapped[int] = mapped_column(index=True)
    quotation_id: Mapped[int] = mapped_column()
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|approved|rejected
    justification: Mapped[str | None] = mapped_column(Text)
    requested_by: Mapped[int] = mapped_column()
    decided_by: Mapped[int | None] = mapped_column()
    comment: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = tenant_args(
        ("request_id", "procurement_requests"),
        ("quotation_id", "supplier_quotations"),
        ("requested_by", "users"),
        ("decided_by", "users"),
        extra=(
            Index(
                "uq_approvals_active_request",
                "request_id",
                unique=True,
                postgresql_where=text("status <> 'rejected'"),
            ),
        ),
    )


class PurchaseOrder(Tenant, Base):
    __tablename__ = "purchase_orders"
    number: Mapped[str] = mapped_column(String(100))
    supplier_id: Mapped[int] = mapped_column(index=True)
    request_id: Mapped[int | None] = mapped_column()
    document_id: Mapped[int | None] = mapped_column()
    currency: Mapped[str] = mapped_column(String(3))
    vat_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    order_date: Mapped[date | None] = mapped_column(Date)
    expected_date: Mapped[date | None] = mapped_column(Date)
    delivery_fee: Mapped[Decimal] = mapped_column(
        Money, default=Decimal(0)
    )  # header discount is in unit prices
    status: Mapped[str] = mapped_column(String(20), default="open")
    __table_args__ = tenant_args(
        ("supplier_id", "suppliers"),
        ("request_id", "procurement_requests"),
        ("document_id", "documents"),
        extra=(
            UniqueConstraint("org_id", "number"),
            Index(
                "uq_purchase_orders_from_approval",
                "org_id",
                "request_id",
                unique=True,
                postgresql_where=text("request_id is not null and document_id is null"),
            ),
        ),
    )


class PurchaseOrderLine(Tenant, Base):
    __tablename__ = "purchase_order_lines"
    po_id: Mapped[int] = mapped_column(index=True)
    line_no: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(String(1000))
    quantity: Mapped[Decimal] = mapped_column(Qty)
    unit_price: Mapped[Decimal] = mapped_column(Money)
    __table_args__ = tenant_args(
        ("po_id", "purchase_orders"),
        extra=(
            CheckConstraint("quantity > 0", name="qty_positive"),
            CheckConstraint("unit_price >= 0", name="price_not_negative"),
        ),
    )


class GoodsReceipt(Tenant, Base):
    __tablename__ = "goods_receipts"
    number: Mapped[str] = mapped_column(String(100))
    po_id: Mapped[int] = mapped_column(index=True)
    document_id: Mapped[int | None] = mapped_column()
    received_date: Mapped[date] = mapped_column(Date)
    __table_args__ = tenant_args(
        ("po_id", "purchase_orders"),
        ("document_id", "documents"),
        extra=(UniqueConstraint("org_id", "number"),),
    )


class GoodsReceiptLine(Tenant, Base):
    __tablename__ = "goods_receipt_lines"
    grn_id: Mapped[int] = mapped_column(index=True)
    po_line_id: Mapped[int] = mapped_column()
    quantity: Mapped[Decimal] = mapped_column(Qty)
    rejected_quantity: Mapped[Decimal] = mapped_column(Qty, default=Decimal(0))
    __table_args__ = tenant_args(
        ("grn_id", "goods_receipts"),
        ("po_line_id", "purchase_order_lines"),
        extra=(
            CheckConstraint(
                "quantity >= 0 and rejected_quantity >= 0 and rejected_quantity <= quantity", name="qty_range"
            ),
        ),
    )


class Invoice(Tenant, Base):
    """number is deliberately not unique: duplicates must be recorded and flagged, not rejected."""

    __tablename__ = "invoices"
    number: Mapped[str] = mapped_column(String(100), index=True)
    supplier_id: Mapped[int] = mapped_column(index=True)
    po_id: Mapped[int | None] = mapped_column()
    document_id: Mapped[int | None] = mapped_column()
    currency: Mapped[str] = mapped_column(String(3))
    invoice_date: Mapped[date | None] = mapped_column(Date)
    discount: Mapped[Decimal] = mapped_column(Money, default=Decimal(0))
    delivery_fee: Mapped[Decimal] = mapped_column(Money, default=Decimal(0))
    stated_vat: Mapped[Decimal | None] = mapped_column(Money)
    stated_total: Mapped[Decimal | None] = mapped_column(Money)
    status: Mapped[str] = mapped_column(String(20), default="received")  # received|cleared|held|disputed
    __table_args__ = tenant_args(
        ("supplier_id", "suppliers"), ("po_id", "purchase_orders"), ("document_id", "documents")
    )


class InvoiceLine(Tenant, Base):
    __tablename__ = "invoice_lines"
    invoice_id: Mapped[int] = mapped_column(index=True)
    po_line_id: Mapped[int | None] = mapped_column()
    description: Mapped[str] = mapped_column(String(1000))
    quantity: Mapped[Decimal] = mapped_column(Qty)
    unit_price: Mapped[Decimal] = mapped_column(Money)
    __table_args__ = tenant_args(
        ("invoice_id", "invoices"),
        ("po_line_id", "purchase_order_lines"),
        extra=(
            CheckConstraint("quantity > 0", name="qty_positive"),
            CheckConstraint("unit_price >= 0", name="price_not_negative"),
        ),
    )


class Reconciliation(Tenant, Base):
    __tablename__ = "reconciliations"
    invoice_id: Mapped[int] = mapped_column(index=True)
    status: Mapped[str] = mapped_column(String(20))  # matched|partial|unmatched
    exposure: Mapped[Decimal] = mapped_column(Money)
    result: Mapped[dict] = mapped_column(JSON)
    __table_args__ = tenant_args(("invoice_id", "invoices"))


class Alert(Tenant, Base):
    __tablename__ = "anomaly_alerts"
    category: Mapped[str] = mapped_column(String(30))  # statistical|rule|risk|discrepancy
    code: Mapped[str] = mapped_column(String(50))
    severity: Mapped[str] = mapped_column(String(10))
    message: Mapped[str] = mapped_column(Text)
    evidence: Mapped[dict] = mapped_column(JSON)
    fingerprint: Mapped[str] = mapped_column(String(200))
    subject_type: Mapped[str] = mapped_column(String(30))
    subject_id: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open|confirmed|dismissed
    reviewed_by: Mapped[int | None] = mapped_column()
    review_note: Mapped[str | None] = mapped_column(Text)
    __table_args__ = tenant_args(("reviewed_by", "users"), extra=(UniqueConstraint("org_id", "fingerprint"),))


class AuditEvent(Tenant, Base):
    __tablename__ = "audit_events"
    user_id: Mapped[int | None] = mapped_column()
    action: Mapped[str] = mapped_column(String(60))
    subject_type: Mapped[str] = mapped_column(String(40))
    subject_id: Mapped[int | None] = mapped_column(Integer)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = tenant_args(("user_id", "users"))
