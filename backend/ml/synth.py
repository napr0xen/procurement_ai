"""Synthetic procurement documents with ground truth. All names and figures are invented.

`python -m ml.synth ../data/samples` writes the demonstration set.
"""

import io
import json
import random
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np
import openpyxl
import pypdfium2
from PIL import Image, ImageFilter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

D = Decimal
STYLES = getSampleStyleSheet()


def money(x) -> str:
    return f"{x:,.2f}"


def totals(spec: dict) -> tuple[D, D, D]:
    sub = sum((D(q) * D(p) for _, q, p in spec["lines"]), D(0))
    taxable = sub - D(spec.get("discount", 0)) + D(spec.get("delivery_fee") or 0)
    vat = (taxable * D(spec.get("vat_rate", 5)) / 100).quantize(D("0.01"))
    return sub, vat, taxable + vat


def pdf(spec: dict) -> bytes:
    """Layouts: 'classic' (boxed table), 'rate' (rate-before-qty, no grid), 'modern' (part numbers)."""
    sub, vat, total = totals(spec)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=36, rightMargin=36, invariant=1)
    normal = STYLES["Normal"]
    cur = spec.get("currency", "AED")
    layout = spec.get("layout", "classic")
    story = [Paragraph(f"<b>{spec['supplier']}</b>", STYLES["Title"])]
    if spec.get("trn"):
        story.append(Paragraph(f"TRN: {spec['trn']}", normal))
    story += [Paragraph(spec.get("title", "QUOTATION"), STYLES["Heading2"])]
    story += [Paragraph(f"{label}: {value}", normal) for label, value in spec.get("head", [])]
    story.append(Spacer(1, 14))
    cell = lambda s: Paragraph(s, normal)
    lines = spec["lines"]
    if layout == "rate":
        rows = [["Item Description", "Rate", "Qty", "Total"]]
        rows += [[cell(d), money(D(p)), str(q), money(D(q) * D(p))] for d, q, p in lines]
        widths, grid = [280, 80, 45, 90], []
    elif layout == "modern":
        rows = [["Sr", "Part No", "Product Details", "Quantity", "Unit Cost", "Line Total"]]
        rows += [
            [str(i), f"PN-{1000 + i}", cell(d), str(q), money(D(p)), money(D(q) * D(p))]
            for i, (d, q, p) in enumerate(lines, 1)
        ]
        widths, grid = [24, 56, 225, 50, 70, 85], [("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.grey)]
    else:
        rows = [["#", "Description", "Qty", f"Unit Price ({cur})", "Amount"]]
        rows += [
            [str(i), cell(d), str(q), money(D(p)), money(D(q) * D(p))] for i, (d, q, p) in enumerate(lines, 1)
        ]
        widths, grid = [24, 270, 40, 90, 90], [("GRID", (0, 0), (-1, -1), 0.5, colors.black)]
    story.append(
        Table(
            rows,
            colWidths=widths,
            style=TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("ALIGN", (-3, 0), (-1, -1), "RIGHT"),
                    *grid,
                ]
            ),
        )
    )
    story.append(Spacer(1, 10))
    if spec.get("priced", True):
        summary = [["Subtotal", money(sub)]]
        if spec.get("discount"):
            summary.append(["Discount", money(D(spec["discount"]))])
        if spec.get("delivery_fee") is not None:
            summary.append(["Delivery Charges", money(D(spec["delivery_fee"]))])
        summary += [[f"VAT {spec.get('vat_rate', 5)}%", money(vat)], [f"Grand Total ({cur})", money(total)]]
        story.append(
            Table(
                summary,
                colWidths=[150, 100],
                hAlign="RIGHT",
                style=TableStyle([("ALIGN", (1, 0), (1, -1), "RIGHT")]),
            )
        )
    story.append(Spacer(1, 14))
    story += [Paragraph(f"{label}: {value}", normal) for label, value in spec.get("terms", [])]
    doc.build(story)
    return buf.getvalue()


def scan(pdf_bytes: bytes, rng: random.Random, dpi: int = 170) -> bytes:
    """Rasterise with slight rotation, blur and noise, as a phone or flatbed scan would."""
    page = pypdfium2.PdfDocument(pdf_bytes)[0]
    img = page.render(scale=dpi / 72).to_pil().convert("L")
    img = img.rotate(rng.uniform(-2.0, 2.0), fillcolor=255, expand=True, resample=Image.Resampling.BICUBIC)
    img = img.filter(ImageFilter.GaussianBlur(0.5))
    noise = np.random.default_rng(rng.randrange(2**31)).normal(0, 9, (img.height, img.width))
    out = io.BytesIO()
    Image.fromarray(np.clip(np.asarray(img) + noise, 0, 255).astype(np.uint8)).save(out, "PNG")
    return out.getvalue()


def xlsx(spec: dict) -> bytes:
    sub, vat, total = totals(spec)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append([spec["supplier"]])
    ws.append([spec.get("title", "QUOTATION")])
    for label, value in spec.get("head", []):
        ws.append([f"{label}:", value])
    ws.append([])
    ws.append(["S.No", "Product", "Qty", "Unit Price", "Total"])
    for i, (d, q, p) in enumerate(spec["lines"], 1):
        ws.append([i, d, q, float(p), float(D(q) * D(p))])
    ws.append([None, "Subtotal", None, None, float(sub)])
    if spec.get("delivery_fee") is not None:
        ws.append([None, "Shipping", None, None, float(spec["delivery_fee"])])
    ws.append([None, f"VAT {spec.get('vat_rate', 5)}%", None, None, float(vat)])
    ws.append([None, "Total", None, None, float(total)])
    ws.append([])
    for label, value in spec.get("terms", []):
        ws.append([f"{label}: {value}"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- acceptance scenario

LAPTOP = "Dell Latitude 5450 laptop, 16GB RAM, 512GB SSD, Windows 11 Pro"
DOCK = "Dell WD19S USB-C docking station 130W"
REQUEST_ITEMS = [(LAPTOP, 50), (DOCK, 50)]

SUPPLIER_A = {
    "supplier": "Gulf Tech Distribution LLC",
    "trn": "100200300400003",
    "layout": "classic",
    "head": [
        ("Quotation No", "GTD-2026-0142"),
        ("Date", "15/12/2026"),
        ("Validity", "30 days"),
        ("Currency", "AED"),
    ],
    "lines": [
        ("Dell Latitude 5450, 16GB RAM, 512GB SSD, Windows 11 Pro", 50, "3450.00"),
        (DOCK, 50, "620.00"),
    ],
    "delivery_fee": 500,
    "terms": [
        ("Payment Terms", "30 days from invoice date"),
        ("Delivery", "2 weeks from PO"),
        ("Warranty", "3 years onsite"),
    ],
}
SUPPLIER_B = {  # scanned; warranty not stated; Windows Home instead of Pro
    "supplier": "Emirates Office Systems FZE",
    "layout": "rate",
    "title": "PRICE QUOTATION",
    "head": [("Quote Ref", "EOS/Q/8871"), ("Date", "17/12/2026"), ("Valid Until", "31/01/2027")],
    "lines": [
        ("Dell Laptop 5450, 512GB SSD, 16 GB, Win 11 Home", 50, "3190.00"),
        ("Dock WD19S 130W Dell USB-C", 50, "585.00"),
    ],
    "terms": [("Terms of Payment", "50% advance, balance on delivery"), ("Lead Time", "10 working days")],
}
SUPPLIER_C = {  # spreadsheet, US dollars, short warranty
    "supplier": "Horizon Global Trading Inc",
    "title": "Sales Quotation",
    "currency": "USD",
    "vat_rate": 0,
    "head": [
        ("Quotation No", "HG-55019"),
        ("Date", "2026-12-18"),
        ("Valid Until", "2027-02-18"),
        ("Currency", "USD"),
    ],
    "lines": [
        ("Latitude 5450 Notebook, 16GB/512GB, Win 11 Pro", 50, "905.00"),
        ("WD19S Docking Station", 50, "165.00"),
    ],
    "delivery_fee": 1200,
    "terms": [("Payment Terms", "45 days"), ("Delivery Time", "4-5 weeks"), ("Warranty", "1 year")],
}


def reconciliation_documents() -> dict[str, bytes]:
    """PO for 50, 45 received, 50 invoiced."""
    po = {
        "supplier": "Alnoor Retail Group",
        "title": "PURCHASE ORDER",
        "layout": "classic",
        "head": [
            ("PO Number", "PO-2026-0007"),
            ("Date", "20/12/2026"),
            ("Supplier", "Gulf Tech Distribution LLC"),
        ],
        "lines": [("Dell Latitude 5450, 16GB RAM, 512GB SSD", 50, "3450.00")],
    }
    grn = {
        "supplier": "Alnoor Retail Group",
        "title": "GOODS RECEIVED NOTE",
        "layout": "classic",
        "priced": False,
        "head": [
            ("GRN No", "GRN-0031"),
            ("Received Date", "05/01/2027"),
            ("PO Ref", "PO-2026-0007"),
            ("Supplier", "Gulf Tech Distribution LLC"),
        ],
        "lines": [("Dell Latitude 5450, 16GB RAM, 512GB SSD", 45, "0")],
    }
    inv = {
        "supplier": "Gulf Tech Distribution LLC",
        "title": "TAX INVOICE",
        "layout": "classic",
        "trn": "100200300400003",
        "head": [("Invoice No", "INV-90412"), ("Invoice Date", "06/01/2027"), ("PO Ref", "PO-2026-0007")],
        "lines": [("Dell Latitude 5450, 16GB RAM, 512GB SSD", 50, "3450.00")],
    }
    return {"purchase_order.pdf": pdf(po), "goods_received_note.pdf": pdf(grn), "invoice.pdf": pdf(inv)}


def demo_documents() -> dict[str, bytes]:
    return {
        "quotation_gulf_tech.pdf": pdf(SUPPLIER_A),
        "quotation_emirates_office_scan.png": scan(pdf(SUPPLIER_B), random.Random(7)),
        "quotation_horizon_usd.xlsx": xlsx(SUPPLIER_C),
        **reconciliation_documents(),
    }


# ---------------------------------------------------------------- evaluation corpus

NAMES = [
    "Falcon Supplies LLC",
    "Desert Line Trading",
    "Marina IT Solutions FZCO",
    "Oryx Industrial LLC",
    "Palm Office Mart",
    "Crescent Systems FZE",
    "Dune Networks LLC",
    "Harbor Equipment Co",
]
ITEMS = [
    "Dell Latitude 5450 laptop 16GB RAM 512GB SSD",
    "Lenovo ThinkPad E14 Gen 5 8GB 256GB SSD",
    "HP EliteBook 840 G11 Core Ultra 5 16GB 512GB",
    "Cisco CBS350 24 port network switch",
    "Logitech MK270 wireless keyboard and mouse",
    "Samsung 24 inch monitor S24C310",
    "APC Back-UPS 1100VA uninterruptible power supply",
    "Ergonomic office chair with lumbar support",
    "A4 copy paper 80gsm box of 5 reams",
    "HP 415A black toner cartridge",
    "Heavy duty steel shelving unit 5 tier",
    "Safety helmet white EN397",
]


def random_spec(rng: random.Random) -> tuple[dict, dict]:
    """A quotation spec and the ground truth an extractor should recover from it."""
    issued = date(2026, 1, 1) + timedelta(days=rng.randrange(330))
    valid = issued + timedelta(days=rng.choice([15, 30, 60]))
    lines = [
        (d, rng.randrange(1, 200), f"{rng.randrange(20, 9000)}.{rng.choice(['00', '50', '75'])}")
        for d in rng.sample(ITEMS, rng.randrange(1, 6))
    ]
    days, months = rng.choice([7, 14, 21, 30]), rng.choice([12, 24, 36])
    net = rng.choice([15, 30, 45, 60])
    ref = f"Q-{rng.randrange(10000, 99999)}"
    fmt = rng.choice(["%d/%m/%Y", "%Y-%m-%d", "%d %b %Y"])
    spec = {
        "supplier": rng.choice(NAMES),
        "layout": rng.choice(["classic", "rate", "modern"]),
        "head": [
            (rng.choice(["Quotation No", "Quote Ref", "Ref No"]), ref),
            ("Date", issued.strftime(fmt)),
            ("Valid Until", valid.strftime(fmt)),
        ],
        "lines": lines,
        "delivery_fee": rng.choice([None, 0, 150, 750]),
        "terms": [
            ("Payment Terms", f"{net} days"),
            (rng.choice(["Delivery", "Lead Time"]), f"{days} days"),
            (rng.choice(["Warranty", "Warranty Period"]), f"{months} months"),
        ],
    }
    _, vat, total = totals(spec)
    truth = {
        "doc_type": "quotation",
        "fields": {
            "reference": ref,
            "issue_date": issued.isoformat(),
            "valid_until": valid.isoformat(),
            "supplier_name": spec["supplier"],
            "payment_terms": f"{net} days",
            "delivery_days": str(days),
            "warranty_months": str(months),
            "total": str(total),
            "vat": str(vat),
            "currency": "AED",
        },
        "lines": [{"description": d, "quantity": str(q), "unit_price": p} for d, q, p in lines],
    }
    return spec, truth


def main(out: str) -> None:
    path = Path(out)
    path.mkdir(parents=True, exist_ok=True)
    for name, data in demo_documents().items():
        (path / name).write_bytes(data)
    (path / "request.json").write_text(
        json.dumps(
            {
                "title": "50 business laptops with docks",
                "items": [{"description": d, "quantity": q} for d, q in REQUEST_ITEMS],
                "min_warranty_months": 36,
                "max_delivery_days": 30,
            },
            indent=2,
        )
    )
    print("wrote", sorted(p.name for p in path.iterdir()))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "../data/samples")
