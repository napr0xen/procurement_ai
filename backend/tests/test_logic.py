from decimal import Decimal as D

import pytest

from app.costing import Line, Offer, cost
from app.documents import parse as P
from app.matching import best_matches, extract, spec_differences
from app.scoring import DEFAULT_WEIGHTS, credit_days, evaluate

REQUEST = "Dell Latitude 5450 laptop, 16GB RAM, 512GB SSD"
SAME = [
    "Dell Latitude 5450, 16GB RAM, 512GB SSD",
    "Dell Laptop 5450, 512GB SSD, 16 GB",
    "Latitude 5450 Notebook, 16GB/512GB",
]


@pytest.mark.parametrize("text", SAME)
def test_equivalent_descriptions_auto_match(text):
    [(item, score, status)] = best_matches([(1, REQUEST)], [text], 0.8, 0.5)
    assert (item, status) == (1, "auto"), score
    assert spec_differences(extract(REQUEST), extract(text)) == []


@pytest.mark.parametrize(
    "text",
    [
        "Dell Latitude 5440, 16GB RAM, 512GB SSD",
        "Lenovo ThinkPad E14, 16GB, 512GB SSD",
        "HP USB-C Dock G5",
        "Laptop carry case",
    ],
)
def test_different_products_never_auto_match(text):
    [(_, _, status)] = best_matches([(1, REQUEST)], [text], 0.8, 0.5)
    assert status != "auto"


def test_distinctive_model_code_matches_without_brand_but_bare_number_does_not():
    [a] = best_matches([(1, "Dell WD19S USB-C docking station 130W")], ["WD19S Docking Station"], 0.8, 0.5)
    [b] = best_matches([(1, REQUEST)], ["5450 laptop 16GB 512GB SSD"], 0.8, 0.5)
    assert (a[2], b[2]) == ("auto", "review")


def test_spec_shortfall_and_excess_are_reported():
    diffs = spec_differences(extract(REQUEST), extract("Dell Latitude 5450 8GB RAM 1TB SSD"))
    assert {d["spec"]: d["status"] for d in diffs} == {"RAM (GB)": "mismatch", "Storage (GB)": "exceeds"}


def test_cost_uses_requested_quantity_and_decimal_math():
    offer = Offer([Line(1, D(45), D("3000.10"))], discount=D(0), delivery_fee=D(250), vat_rate=D(5))
    c = cost(offer, {1: D(50)}, D(5))
    assert c.total_ex_vat == D("150255.00")
    assert c.vat == D("7512.75") and c.total_inc_vat == D("157767.75")
    assert any("differs from requested" in n for n in c.notes)


def test_cost_vat_inclusive_prices_and_wrong_stated_total():
    offer = Offer([Line(1, D(2), D(105))], vat_rate=D(5), prices_include_vat=True, stated_total=D(999))
    c = cost(offer, {1: D(2)}, D(5))
    assert (c.total_ex_vat, c.total_inc_vat) == (D("200.00"), D("210.00"))
    assert c.issues


def test_unpriced_item_is_incomplete_not_free():
    c = cost(Offer([Line(1, D(1), D(10))]), {1: D(1), 2: D(1)}, D(5))
    assert not c.complete and c.missing_items == [2]


def offer(i, total, **kw):
    base = dict(
        id=i,
        total=D(total) if total else None,
        compliance=1.0,
        delivery_days=10,
        warranty_months=36,
        payment_terms="30 days",
        history=None,
        expired=False,
        unconfirmed_matches=False,
    )
    return base | kw


def test_cheapest_but_non_compliant_is_not_recommended():
    ranked = evaluate([offer(1, "100", compliance=0.5), offer(2, "130")], DEFAULT_WEIGHTS, 36, 30)
    assert ranked[0]["quotation_id"] == 2 and not ranked[1]["eligible"]


def test_missing_is_neutral_and_visible():
    [r] = evaluate([offer(1, "100", warranty_months=None)], DEFAULT_WEIGHTS, None, None)
    assert r["criteria"]["warranty"]["score"] is None and "Warranty" in r["missing"]
    assert r["score_range"][0] < r["score"] < r["score_range"][1]


def test_payment_terms():
    assert credit_days("50% advance, balance on delivery") == (0, 50)
    assert credit_days("Net 45 days") == (45, 0)
    assert credit_days("to be discussed") == (None, 0)


def test_amounts_dates_durations():
    assert P.parse_amount("AED 1,234.50") == D("1234.50")
    assert P.parse_amount("1.234,50 €") == D("1234.50")
    assert P.parse_amount("٣١٥٠") == D(3150)
    assert P.parse_amount("5450 laptop") is None
    assert P.parse_date("03/04/2026").isoformat() == "2026-04-03"
    assert P.parse_date("12 December 2026").isoformat() == "2026-12-12"
    assert P.parse_duration_days("2-3 weeks") == 21
    assert P.parse_months("Three years onsite") == 36
