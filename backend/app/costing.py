"""All money arithmetic. Decimal only; no model ever computes a figure."""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
HUNDRED = Decimal(100)


def money(d: Decimal) -> Decimal:
    return d.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class Line:
    request_item_id: int | None
    quantity: Decimal | None
    unit_price: Decimal | None
    discount_pct: Decimal = Decimal(0)


@dataclass
class Offer:
    lines: list[Line]
    discount: Decimal = Decimal(0)
    delivery_fee: Decimal | None = None
    vat_rate: Decimal | None = None
    prices_include_vat: bool = False
    stated_subtotal: Decimal | None = None
    stated_vat: Decimal | None = None
    stated_total: Decimal | None = None


@dataclass
class Cost:
    """Cost of buying the *requested* quantities, in the supplier's currency."""

    net_goods: Decimal = Decimal(0)
    discount: Decimal = Decimal(0)
    delivery: Decimal = Decimal(0)
    vat: Decimal = Decimal(0)
    total_ex_vat: Decimal = Decimal(0)
    total_inc_vat: Decimal = Decimal(0)
    missing_items: list[int] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return not self.missing_items


def line_net(quantity: Decimal, unit_price: Decimal, discount_pct: Decimal = Decimal(0)) -> Decimal:
    return money(quantity * unit_price * (1 - discount_pct / HUNDRED))


def discount_factor(lines: list[tuple[Decimal, Decimal]], discount: Decimal) -> Decimal:
    """Multiplier that spreads a header discount over unit prices."""
    goods = sum((q * p for q, p in lines), Decimal(0))
    return 1 - min(discount, goods) / goods if goods else Decimal(1)


def cost(offer: Offer, requested: dict[int, Decimal], default_vat: Decimal) -> Cost:
    c = Cost()
    rate = offer.vat_rate
    if rate is None:
        rate = default_vat
        c.notes.append(f"VAT rate not stated; assumed {default_vat}%")
    ex_vat = 1 / (1 + rate / HUNDRED) if offer.prices_include_vat else Decimal(1)

    priced: dict[int, Line] = {}
    for line in offer.lines:
        if line.request_item_id is not None and line.unit_price is not None:
            priced.setdefault(line.request_item_id, line)
    quoted_goods = sum(
        (
            line_net(ln.quantity, ln.unit_price, ln.discount_pct)
            for ln in offer.lines
            if ln.quantity is not None and ln.unit_price is not None
        ),
        Decimal(0),
    )
    for item_id, qty in requested.items():
        line = priced.get(item_id)
        if line is None:
            c.missing_items.append(item_id)
            continue
        c.net_goods += line_net(qty, line.unit_price, line.discount_pct) * ex_vat
        if line.quantity is not None and line.quantity != qty:
            c.notes.append(
                f"Quoted quantity {line.quantity.normalize():f} differs from requested {qty.normalize():f}; "
                "repriced at the requested quantity"
            )
    c.net_goods = money(c.net_goods)
    # A header discount applies to what was quoted; scale it to what is being compared.
    if offer.discount and quoted_goods:
        c.discount = money(offer.discount * ex_vat * min(Decimal(1), c.net_goods / (quoted_goods * ex_vat)))
    if offer.delivery_fee is None:
        c.notes.append("Delivery charge not stated; comparison assumes none")
    else:
        c.delivery = money(offer.delivery_fee * ex_vat)
    c.total_ex_vat = money(c.net_goods - c.discount + c.delivery)
    c.vat = money(c.total_ex_vat * rate / HUNDRED)
    c.total_inc_vat = c.total_ex_vat + c.vat

    _verify_document(offer, rate, ex_vat, quoted_goods, c)
    return c


def _verify_document(offer: Offer, rate: Decimal, ex_vat: Decimal, goods: Decimal, c: Cost) -> None:
    """Check the supplier's own arithmetic against what was extracted."""
    tol = Decimal("1.00")
    if not goods:
        return
    if offer.stated_subtotal is not None and abs(offer.stated_subtotal - goods) > tol:
        # Some documents subtract the discount or add delivery before the subtotal.
        alternatives = (goods - offer.discount, goods - offer.discount + (offer.delivery_fee or 0))
        if all(abs(offer.stated_subtotal - a) > tol for a in alternatives):
            c.issues.append(
                f"Stated subtotal {offer.stated_subtotal:,.2f} differs from line items {goods:,.2f}"
            )
    if offer.stated_total is not None:
        base = goods - offer.discount + (offer.delivery_fee or Decimal(0))
        expected = base if offer.prices_include_vat else base * (1 + rate / HUNDRED)
        no_vat_stated = offer.stated_vat == 0
        if abs(offer.stated_total - money(expected)) > tol and not (
            no_vat_stated and abs(offer.stated_total - base) <= tol
        ):
            c.issues.append(
                f"Stated total {offer.stated_total:,.2f} differs from calculated {money(expected):,.2f}"
            )
