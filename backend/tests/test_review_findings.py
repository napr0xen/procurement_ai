"""Regressions for the independent review."""

import time

import pytest

from app.security import login_limit
from ml import synth

from .test_api import REQUEST

PO = (
    b"Alnoor\nPURCHASE ORDER\nPO Number: PO-X1\nSupplier: Dune Networks LLC\n"
    b"Description,Qty,Unit Price\nSteel shelving,10,100\n"
)


def upload_status(api, doc):
    return api.get(f"/documents/{doc['id']}")


def test_upload_needs_the_permission_of_the_record_it_creates(new_org):
    admin = new_org()
    officer, finance = admin.add_user("Procurement officer"), admin.add_user("Finance")
    doc = officer.upload("po.csv", PO, doc_type="purchase_order")
    assert "finance" in upload_status(admin, doc)["error"]
    assert admin.get("/purchase-orders") == []
    finance.post(f"/documents/{doc['id']}/reprocess")
    assert [p["number"] for p in admin.get("/purchase-orders")] == ["PO-X1"]


def test_zero_day_delivery_cannot_exceed_full_marks():
    from decimal import Decimal

    from app.scoring import DEFAULT_WEIGHTS, evaluate

    base = {
        "total": Decimal(100),
        "compliance": 1.0,
        "warranty_months": 12,
        "payment_terms": "30 days",
        "history": None,
        "expired": False,
        "unconfirmed_matches": False,
    }
    ranked = evaluate(
        [base | {"id": 1, "delivery_days": 30}, base | {"id": 2, "delivery_days": 0}],
        DEFAULT_WEIGHTS,
        None,
        None,
    )
    assert all(r["criteria"]["delivery"]["score"] <= 100 and r["score"] <= 100 for r in ranked)


def test_negative_values_from_a_document_are_refused(new_org):
    admin = new_org()
    doc = admin.upload("po.csv", PO.replace(b",10,100", b",-10,100"), doc_type="purchase_order")
    assert "impossible" in upload_status(admin, doc)["error"]
    assert admin.get("/purchase-orders") == []


def test_order_matches_the_approved_total_and_has_one_line_per_item(new_org):
    admin = new_org()
    rid = admin.post(
        "/requests",
        json={
            "title": "Shelves",
            "items": [{"description": "Dell Latitude 5450 16GB 512GB SSD", "quantity": 10}],
        },
    )["id"]
    csv = (
        b"Dune Networks LLC\nQUOTATION\nDescription,Qty,Unit Price\n"
        b"Dell Latitude 5450 16GB 512GB SSD,10,100\nLatitude 5450 16GB/512GB,10,90\n"
    )
    admin.upload("q.csv", csv, request_id=rid)
    quote = admin.get(f"/requests/{rid}/comparison")["suppliers"][0]["quotation"]["id"]
    admin.patch(f"/quotations/{quote}", json={"discount": "190", "delivery_fee": "50"})
    approved = admin.get(f"/requests/{rid}/comparison")["suppliers"][0]["comparable_total"]
    approval = admin.post(
        f"/requests/{rid}/approvals", json={"quotation_id": quote, "justification": "only one"}
    )
    admin.add_user("Approver").post(f"/approvals/{approval['id']}/decision", json={"approve": True})
    admin.post(f"/approvals/{approval['id']}/purchase-order", json={"number": "PO-9"})
    [po] = admin.get("/purchase-orders")
    assert len(po["lines"]) == 1 and po["total"] == approved


def test_an_earlier_invoice_cannot_be_cleared_after_its_replacement(new_org):
    admin = new_org()
    admin.upload("po.csv", PO, doc_type="purchase_order")
    [po] = admin.get("/purchase-orders")
    admin.post(
        f"/purchase-orders/{po['id']}/receipts",
        json={
            "number": "G1",
            "received_date": "2026-12-01",
            "lines": [{"po_line_id": po["lines"][0]["id"], "quantity": 10}],
        },
    )

    def invoice(number, date):
        inv = admin.post(
            "/invoices",
            json={
                "number": number,
                "supplier_id": po["supplier_id"],
                "po_id": po["id"],
                "currency": "AED",
                "invoice_date": date,
                "lines": [{"description": "Steel shelving", "quantity": 10, "unit_price": 100}],
            },
        )
        assert admin.post(f"/invoices/{inv['id']}/reconcile")["status"] == "matched"
        return inv["id"]

    a = invoice("A-1", "2026-12-02")
    admin.post(f"/invoices/{a}/status", json={"status": "disputed"})
    b = invoice("B-2", "2026-12-03")
    admin.post(f"/invoices/{b}/status", json={"status": "cleared"})
    admin.post(f"/invoices/{a}/status", json={"status": "cleared"}, expect=422)


def test_unlisted_currency_is_not_treated_as_the_base_currency(new_org):
    admin = new_org()
    rid = admin.post("/requests", json=REQUEST)["id"]
    csv = (
        f'Dune Networks LLC\nQUOTATION\nCurrency: XAF\nDescription,Qty,Unit Price\n"{synth.LAPTOP}",50,1000\n'
    ).encode()
    admin.upload("q.csv", csv, request_id=rid)
    [card] = admin.get(f"/requests/{rid}/comparison")["suppliers"]
    assert card["currency"] == "XAF" and card["comparable_total"] is None


def test_oversized_spreadsheet_is_rejected(new_org):
    admin = new_org()
    doc = admin.upload("big.csv", (b"a," * 100 + b"\n") * 400)
    assert "filled cells" in upload_status(admin, doc)["error"]


def test_reprocessing_without_permission_changes_nothing(new_org):
    admin = new_org()
    rid = admin.post("/requests", json=REQUEST)["id"]
    csv = b"Dune Networks LLC\nQUOTATION\nDescription,Qty,Unit Price\nDell Latitude 5450,50,100\n"
    doc = admin.upload("q.csv", csv, request_id=rid)["id"]
    admin.add_user("Finance").post(f"/documents/{doc}/reprocess", expect=403)
    assert [q["document_id"] for q in admin.get("/quotations")] == [doc]


def test_extracted_record_is_audited_to_whoever_reprocessed(new_org):
    admin = new_org()
    csv = (
        b"Alnoor\nPURCHASE ORDER\nPO Number: PO-X2\nSupplier: Dune Networks LLC\n"
        b"Description,Qty,Unit Price\nSteel shelving,10,100\n"
    )
    officer = admin.add_user("Procurement officer")
    doc = officer.upload("po.csv", csv)["id"]
    admin.add_user("Finance").post(f"/documents/{doc}/reprocess")
    [event] = [e for e in admin.get("/audit") if e["action"] == "purchase_order.extracted"]
    reprocessed = next(e for e in admin.get("/audit") if e["action"] == "document.reprocessed")
    assert event["user_id"] == reprocessed["user_id"]


def test_one_address_cannot_spray_many_accounts(client):
    login_limit.hits.clear()
    codes = [
        client.post("/api/auth/login", json={"email": f"n{i}@example.com", "password": "x" * 10}).status_code
        for i in range(52)
    ]
    login_limit.hits.clear()
    assert codes[0] == 401 and codes[-1] == 429


def test_retyping_a_document_with_finance_records_needs_finance(new_org):
    admin = new_org()
    csv = (
        b"Alnoor\nPURCHASE ORDER\nPO Number: PO-X3\nSupplier: Dune Networks LLC\n"
        b"Description,Qty,Unit Price\nSteel shelving,10,100\n"
    )
    doc = admin.upload("po.csv", csv)["id"]
    officer = admin.add_user("Procurement officer")
    officer.post(f"/documents/{doc}/reprocess?doc_type=quotation", expect=403)


def test_long_digit_runs_do_not_stall_the_parser(new_org):
    admin = new_org()
    csv = b"QUOTATION\n" + (b"Delivery: " + b"1" * 1900 + b"\n") * 140
    started = time.monotonic()
    admin.upload("digits.csv", csv)
    assert time.monotonic() - started < 20


@pytest.mark.parametrize("filler", [b"1", b" "])
def test_long_runs_in_one_cell_do_not_stall_the_parser(new_org, filler):
    admin = new_org()
    csv = b"QUOTATION\n" + (b'"Delivery: 1' + filler * 480 + b'x"\n') * 500
    started = time.monotonic()
    admin.upload("runs.csv", csv)
    assert time.monotonic() - started < 20


def test_document_with_too_much_text_is_rejected(new_org):
    admin = new_org()
    doc = admin.upload("big.csv", (("a" * 1900 + "\n") * 200).encode())["id"]
    assert "too much text" in admin.get(f"/documents/{doc}")["error"]
