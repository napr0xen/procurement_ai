"""Rows -> document type, header fields and line items, each with provenance and confidence.

Deterministic rules only. Document text is data: nothing in it is ever executed or obeyed.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from .layout import Cell, Row

CURRENCIES = (
    "AED",
    "USD",
    "EUR",
    "GBP",
    "SAR",
    "INR",
    "CNY",
    "QAR",
    "OMR",
    "KWD",
    "BHD",
    "JPY",
    "CHF",
    "CAD",
    "AUD",
    "SGD",
    "HKD",
    "SEK",
    "NOK",
    "DKK",
    "TRY",
    "EGP",
    "PKR",
    "ZAR",
    "KRW",
    "THB",
    "MYR",
    "NZD",
)
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,")

DOC_TYPES = {
    "rfq": r"request\s+for\s+quot|\brfq\b",
    "requisition": r"purchase\s+requisition",
    "grn": r"goods\s+rece[a-z]*\s+note|\bgrn\b|delivery\s+note",
    "invoice": r"\binvoice\b|فاتورة",
    "purchase_order": r"purchase\s+order\b",
    "quotation": r"quotation|\bquote\b|proforma|عرض\s*سعر",
}


@dataclass
class Found:
    value: str
    raw: str
    confidence: float
    page: int
    cell: Cell


@dataclass
class Parsed:
    doc_type: str
    fields: dict[str, Found] = field(default_factory=dict)
    lines: list[dict[str, Found]] = field(default_factory=list)


def normalise(text: str) -> str:
    return text.translate(_DIGITS).replace("\u00a0", " ")


def parse_amount(text: str) -> Decimal | None:
    s = normalise(text).strip()
    s = re.sub(r"(?i)\b(" + "|".join(CURRENCIES) + r"|dhs?|درهم)\b\.?|[$€£₹%]|/-", "", s).strip()
    neg = s.startswith("(") and s.endswith(")") or s.startswith("-")
    s = s.strip("()-+ ").replace(" ", "")
    if not re.fullmatch(r"\d[\d.,]*", s):
        return None
    last_comma, last_dot = s.rfind(","), s.rfind(".")
    if last_comma > last_dot and re.search(r",\d{1,2}$", s):  # 1.234,50
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", "")
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    return -d if neg else d


def parse_date(text: str) -> date | None:
    s = normalise(text).strip()
    m = re.search(r"\d{4}-\d{2}-\d{2}", s) or re.search(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}", s)
    m = m or re.search(r"\d{1,2}(?:st|nd|rd|th)?[ -][A-Za-z]{3,9}[ ,-]+\d{4}", s)
    m = m or re.search(r"[A-Za-z]{3,9} \d{1,2},? \d{4}", s)
    if not m:
        return None
    t = re.sub(r"(?<=\d)(st|nd|rd|th)", "", m.group()).replace(",", " ")
    t = re.sub(r"\s+", " ", t)
    # Day-first: the convention in the UAE. ISO dates are unambiguous.
    for fmt in (
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d.%m.%Y",
        "%d/%m/%y",
        "%d %b %Y",
        "%d %B %Y",
        "%d-%b-%Y",
        "%d-%B-%Y",
        "%b %d %Y",
        "%B %d %Y",
    ):
        try:
            return datetime.strptime(t, fmt).date()
        except ValueError:
            continue
    return None


def parse_duration_days(text: str) -> int | None:
    t = normalise(text).lower()
    if re.search(r"ex[- ]?stock|immediate", t):
        return 1
    # Bounded digits: unbounded adjacent groups take cubic time on a long run of numbers.
    m = re.search(
        r"(?<!\d)(\d{1,4})\s*(?:-|to)?\s*(\d{1,4})?\s*(?:working\s+|business\s+|calendar\s+)?(day|week|month)",
        t,
    )
    if not m:
        return None
    n = int(m.group(2) or m.group(1))  # quoted range: plan on the slower end
    return n * {"day": 1, "week": 7, "month": 30}[m.group(3)]


def parse_months(text: str) -> int | None:
    t = normalise(text).lower()
    words = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5"}
    for w, d in words.items():
        t = re.sub(rf"\b{w}\b", d, t)
    m = re.search(r"(?<!\d)(\d{1,3})\s*\)?[- ]*(year|yr|month)", t)
    if not m:
        return None
    return int(m.group(1)) * (1 if m.group(2) == "month" else 12)


def classify(rows: list[Row]) -> str:
    # A title near the top beats a mention in the terms and conditions further down.
    for limit in (8, 10_000):
        head = " \n".join(r.text for r in rows[:limit]).lower()
        hits = [(m.start(), t) for t, p in DOC_TYPES.items() if (m := re.search(p, head))]
        if hits:
            order = list(DOC_TYPES)
            if limit == 8:
                # "request for quotation" contains "quotation": the earlier, more specific type wins ties.
                return min(hits, key=lambda h: (order.index(h[1]) > 1, h[0]))[1]
            return min(hits, key=lambda h: order.index(h[1]))[1]
    return "unknown"


# name -> (label pattern, value parser)
def _text(s: str) -> str | None:
    return s.strip(" :-#|") or None


LABELS: list[tuple[str, str, object]] = [
    ("po_reference", r"(?:p\.?o\.?|purchase order|lpo)\s*(?:ref(?:erence)?|no\.?|number|#)", "ref"),
    (
        "reference",
        r"(?:quotation|quote|invoice|p\.?o\.?|purchase order|lpo|grn|delivery note|document)?"
        r"\s*(?:ref(?:erence)?\.?\s*(?:no\.?)?|no\.?|number|#)",
        "ref",
    ),
    ("valid_until", r"valid(?:ity)?\s*(?:until|till|upto|up to|date)?|expiry(?:\s*date)?|expires", "valid"),
    (
        "issue_date",
        r"(?:issue|invoice|quotation|quote|order|received|delivery|receipt|p\.?o\.?)?\s*date"
        r"(?:d)?(?:\s*of\s*issue)?",
        "date",
    ),
    ("payment_terms", r"(?:terms of payment|payment(?:\s*terms?)?)", "text"),
    (
        "delivery_days",
        r"(?:delivery(?:\s*(?:time|period|lead time|schedule))?|lead\s*time|availability)",
        "days",
    ),
    ("delivery_terms", r"(?:delivery terms?|incoterms?|shipping terms?)", "text"),
    ("warranty_months", r"(?:warranty|guarantee)(?:\s*(?:period|terms?))?", "months"),
    (
        "trn",
        r"(?:trn|vat\s*(?:reg(?:istration)?)?\s*(?:no\.?|number)|tax registration(?:\s*(?:no\.?|number))?)",
        "trn",
    ),
    ("currency", r"(?:currency|all (?:prices|amounts) (?:are )?in)", "currency"),
    ("supplier_name", r"(?:supplier|vendor|from|seller)(?:\s*name)?", "text"),
]
TOTALS: list[tuple[str, str]] = [
    ("subtotal", r"sub[- ]?total|total (?:before|excl)[a-z. ]{0,30}(?:vat|tax)|net (?:amount|total)"),
    ("discount", r"(?:special |trade )?discount"),
    ("delivery_fee", r"(?:delivery|shipping|freight|transport(?:ation)?)(?:\s*(?:charges?|fees?|cost))?"),
    ("vat", r"(?:total )?vat(?:\s*amount)?(?:\s*(?:@|\()?\s*\d+(?:\.\d+)?\s*%\)?)?|tax amount"),
    (
        "total",
        r"(?:grand |net )?total(?:\s*(?:amount|due|payable|incl[a-z. ]{0,30}(?:vat|tax)?))?"
        r"|amount (?:due|payable)|balance due",
    ),
]


def _value_for(kind: str, raw: str) -> str | None:
    if kind == "text":
        return _text(raw)
    if kind == "ref":
        m = re.match(r"\W*([A-Z0-9][A-Z0-9/_.-]*\d[A-Z0-9/_.-]*)", raw, re.IGNORECASE)
        return m.group(1).rstrip(".") if m else None
    if kind == "date":
        d = parse_date(raw)
        return d.isoformat() if d else None
    if kind == "valid":
        d = parse_date(raw)
        if d:
            return d.isoformat()
        n = parse_duration_days(raw)
        return f"+{n}" if n else None
    if kind == "days":
        n = parse_duration_days(raw)
        return str(n) if n is not None else None
    if kind == "months":
        n = parse_months(raw)
        return str(n) if n is not None else None
    if kind == "trn":
        digits = re.sub(r"\D", "", raw)
        return digits if len(digits) == 15 else None
    if kind == "currency":
        # A labelled value we do not list is still a currency; it just has no exchange rate yet.
        if m := re.search(r"\b(?:" + "|".join(CURRENCIES) + r")\b", raw.upper()):
            return m.group()
        m = re.match(r"\W*([A-Z]{3})\b", raw)
        return m.group(1) if m else None
    return None


def _segments(row: Row):
    """Each cell, and cell + next cell (label and value are often separate boxes)."""
    for i, c in enumerate(row.cells):
        if i + 1 < len(row.cells):
            nxt = row.cells[i + 1]
            yield c, f"{c.text}  {nxt.text}", nxt
        yield c, c.text, c


def _header_fields(rows: list[Row], fields: dict[str, Found]) -> None:
    for row in rows:
        for cell, text, value_cell in _segments(row):
            text_n = normalise(text)
            for name, pattern, kind in LABELS:
                if name in fields:
                    continue
                m = re.match(
                    rf"\s*(?:{pattern})(?![a-z])\s*(?:[:#\-–]|\s{{2,}}|(?<=#))\s*(.+)", text_n, re.IGNORECASE
                )
                if not m and kind in ("days", "months", "trn", "ref"):
                    m = re.match(rf"\s*(?:{pattern})\b\s*(.+)", text_n, re.IGNORECASE)
                if not m:
                    continue
                value = _value_for(kind, m.group(1))
                if value is not None:
                    source = value_cell if m.group(1).strip() in value_cell.text else cell
                    fields[name] = Found(
                        value, m.group(1).strip(), round(0.95 * source.conf, 3), row.page, source
                    )


def _totals(row: Row, fields: dict[str, Found]) -> bool:
    """Record a totals row. Returns True if the row is one."""
    text = normalise(row.text).strip()
    for name, pattern in TOTALS:
        m = re.search(rf"(?:^|\s{{2}})(?:{pattern})\s*(?:\([^)]*\))?\s*[:\-]?\s*", text, re.IGNORECASE)
        if not m:
            continue
        tail = text[m.end() :]
        tokens = re.findall(r"\(?-?\d[\d.,]*\)?(?![\d%]|\.\d|\s*%)", tail)
        free = re.match(r"\s*(?:free|nil|included)", tail, re.IGNORECASE)
        amount = Decimal(0) if free else (parse_amount(tokens[-1]) if tokens else None)
        if amount is None:
            continue
        cell = row.cells[-1]
        if name not in fields or name == "total":
            fields[name] = Found(str(abs(amount)), tail.strip(), round(0.95 * cell.conf, 3), row.page, cell)
        rate = re.search(r"(\d+(?:\.\d+)?)\s*%", text)
        if name == "vat" and rate and "vat_rate" not in fields:
            fields["vat_rate"] = Found(rate.group(1), rate.group(), 0.95, row.page, row.cells[0])
        return True
    return False


COLUMNS: list[tuple[str, str]] = [
    ("sno", r"^(?:#|s\.?\s*/?\s*n(?:o)?\.?|sr\.?(?:\s*no\.?)?|sl\.?(?:\s*no\.?)?|line|no\.?)$"),
    ("sku", r"part\s*(?:no|number|#)|sku|item\s*code|product\s*code|^code$|model\s*no"),
    ("description", r"description|^item(?:s|\s*name)?$|product|particulars|details|goods|material"),
    ("ordered", r"order(?:ed)?"),
    ("rejected", r"reject|damaged"),
    ("received", r"rec(?:ei|ie)?v|rec'?d|accepted|delivered"),
    ("quantity", r"qty|quantity|q'ty"),
    ("discount_pct", r"disc"),
    ("unit_price", r"unit\s*(?:price|cost|rate)|price\s*/?\s*(?:per\s*)?unit|^rate|^price|u\.?\s*price"),
    ("amount", r"amount|total|value|line\s*total|ext(?:ended)?"),
    ("uom", r"^(?:uom|unit)$"),
]
NUMERIC = {"ordered", "rejected", "received", "quantity", "discount_pct", "unit_price", "amount"}
END_OF_TABLE = re.compile(
    r"^\s*(?:terms|notes?\b|remarks|payment|warranty|delivery\s*:|bank|authori[sz]ed|thank|validity)",
    re.IGNORECASE,
)


def _header_columns(row: Row) -> dict[str, Cell] | None:
    cols: dict[str, Cell] = {}
    for cell in row.cells:
        t = re.sub(r"\((?:[A-Z]{3}|%)\)", "", normalise(cell.text)).strip()
        for name, pattern in COLUMNS:
            if name not in cols and len(t) < 30 and re.search(pattern, t, re.IGNORECASE):
                cols[name] = cell
                break
    has_qty = cols.keys() & {"quantity", "received", "ordered"}
    if "description" in cols and (has_qty or "unit_price" in cols):
        return cols
    return None


def _assign(cell: Cell, cols: dict[str, Cell]) -> str:
    """Nearest header by left, centre or right edge, so any column alignment works."""
    numeric = parse_amount(cell.text) is not None

    def distance(item):
        name, h = item
        d = min(abs(cell.x0 - h.x0), abs(cell.x1 - h.x1), abs((cell.x0 + cell.x1) - (h.x0 + h.x1)) / 2)
        # Text does not belong under numeric columns.
        return (not numeric and name in NUMERIC | {"sno"}, d)

    return min(cols.items(), key=distance)[0]


def _items(rows: list[Row], fields: dict[str, Found]) -> tuple[list[dict[str, Found]], set[int]]:
    lines: list[dict[str, Found]] = []
    used: set[int] = set()
    cols: dict[str, Cell] | None = None
    for i, row in enumerate(rows):
        if found := _header_columns(row):
            cols = found
            used.add(i)
            m = re.search(r"\b(" + "|".join(CURRENCIES) + r")\b", row.text)
            if m and "currency" not in fields:
                fields["currency"] = Found(m.group(1), m.group(1), 0.9, row.page, row.cells[0])
            continue
        if cols is None:
            continue
        if _totals(row, fields):
            used.add(i)
            cols = None if "total" in fields else cols
            continue
        if END_OF_TABLE.search(row.text):
            cols = None
            continue
        parts: dict[str, list[Cell]] = {}
        for cell in row.cells:
            parts.setdefault(_assign(cell, cols), []).append(cell)
        line: dict[str, Found] = {}
        for name, cells in parts.items():
            raw = " ".join(c.text for c in cells)
            if name in NUMERIC:
                m = re.match(r"\s*[^\d(-]*\(?-?\d[\d.,]*\)?", normalise(raw))
                value = parse_amount(m.group()) if m else None
                if value is None:
                    continue
                raw_value = str(value)
            else:
                raw_value = raw.strip()
            conf = round(min(c.conf for c in cells), 3)
            line[name] = Found(raw_value, raw, conf, row.page, cells[0])
        priced = line.keys() & {"quantity", "received", "unit_price", "amount", "ordered"}
        if priced and "description" in line:
            lines.append(line)
            used.add(i)
        elif lines and set(line) == {"description"} and row.page == lines[-1]["description"].page:
            prev = lines[-1]["description"]
            prev.value = f"{prev.value} {line['description'].value}"
            prev.raw = prev.value
            used.add(i)
    return lines, used


def parse(rows: list[Row]) -> Parsed:
    doc = Parsed(classify(rows))
    lines, used = _items(rows, doc.fields)
    doc.lines = lines
    rest = [r for i, r in enumerate(rows) if i not in used]
    _header_fields(rest, doc.fields)
    for row in rest:
        _totals(row, doc.fields)

    full = normalise("\n".join(r.text for r in rows))
    if "currency" not in doc.fields:
        codes = re.findall(r"\b(" + "|".join(CURRENCIES) + r")\b", full)
        guess = (
            max(set(codes), key=codes.count)
            if codes
            else ("AED" if re.search(r"\bdhs?\b|درهم", full, re.IGNORECASE) else None)
        )
        if guess and rows:
            doc.fields["currency"] = Found(guess, guess, 0.8, rows[0].page, rows[0].cells[0])

    # Checked line by line: a lookahead over the whole text is quadratic on long lines.
    inclusive = re.compile(r"(?i)\b(?:inclusive of|incl(?:\.|uding)?|includes)\s*(?:\d+%\s*)?vat\b")
    if "vat" not in doc.fields and any(
        (m := inclusive.search(line)) and "total" not in line[m.end() :].lower() for line in full.split("\n")
    ):
        doc.fields["prices_include_vat"] = Found(
            "true", "inclusive of VAT", 0.8, rows[0].page, rows[0].cells[0]
        )

    # The issuer's letterhead is normally the first line of a quotation or invoice.
    if "supplier_name" not in doc.fields and doc.doc_type in ("quotation", "invoice", "grn", "unknown"):
        for row in rows[:5]:
            cell = row.cells[0]
            if (
                re.search(r"[A-Za-z\u0600-\u06ff]{3}", cell.text)
                and classify([Row(row.page, [cell])]) == "unknown"
            ):
                doc.fields["supplier_name"] = Found(
                    cell.text, cell.text, round(0.6 * cell.conf, 3), row.page, cell
                )
                break

    for name, pattern in (
        ("supplier_email", r"[\w.+-]{1,64}@[\w-]{1,63}\.[\w.-]{1,190}"),
        ("supplier_phone", r"\+\d[\d ()-]{7,}\d"),
    ):
        for row in rows:
            if m := re.search(pattern, row.text):
                doc.fields[name] = Found(m.group(), m.group(), 0.7, row.page, row.cells[0])
                break

    valid = doc.fields.get("valid_until")
    if valid and valid.value.startswith("+"):
        issued = doc.fields.get("issue_date")
        if issued:
            valid.value = (
                date.fromisoformat(issued.value) + timedelta(days=int(valid.value[1:]))
            ).isoformat()
        else:
            del doc.fields["valid_until"]

    # Arithmetic check lowers confidence instead of silently "fixing" the document.
    for line in doc.lines:
        q, p, a = line.get("quantity"), line.get("unit_price"), line.get("amount")
        if q and p and a:
            gross = Decimal(q.value) * Decimal(p.value)
            if "discount_pct" in line:
                gross *= 1 - Decimal(line["discount_pct"].value) / 100
            if abs(gross - Decimal(a.value)) > Decimal(1):
                for f in (q, p, a):
                    f.confidence = min(f.confidence, 0.4)
    return doc
