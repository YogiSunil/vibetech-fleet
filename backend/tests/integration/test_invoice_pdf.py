from datetime import datetime, timezone
from io import BytesIO
from uuid import uuid4

from pypdf import PdfReader
from sqlalchemy.orm import object_session

from app.models import Customer
from test_financial_api import financial_clients


def create_invoice(client, load_id, number=None, amount="1000", **values):
    payload = {
        "load_id": str(load_id),
        "invoice_number": number or uuid4().hex,
        "issue_date": "2026-01-01",
        "due_date": "2026-01-31",
        "amount": amount,
    }
    payload.update(values)
    return client.post("/api/v1/invoices", json=payload)


def create_payment(client, invoice_id, amount="100", **values):
    payload = {
        "amount": amount,
        "payment_date": "2026-01-01",
        "payment_method": "ach",
        "idempotency_key": str(uuid4()),
    }
    payload.update(values)
    return client.post(f"/api/v1/invoices/{invoice_id}/payments", json=payload)


def pdf_text(response):
    return "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(response.content)).pages)


def test_invoice_pdf_auth_scope_format_and_filename(financial_clients):
    (admin, employee, _, other), anonymous, _, _, delivered, _, _, _ = financial_clients
    created = create_invoice(admin, delivered.id, number='INV / " 21').json()
    path = f"/api/v1/invoices/{created['id']}/pdf"

    response = employee.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'inline; filename="invoice-INV-21.pdf"'
    assert response.headers["cache-control"] == "private, no-store, max-age=0"
    assert response.content.startswith(b"%PDF-")
    assert len(PdfReader(BytesIO(response.content)).pages) == 1
    assert "INV / \" 21" in pdf_text(response)

    attachment = admin.get(path, params={"disposition": "attachment"})
    assert attachment.status_code == 200
    assert attachment.headers["content-disposition"] == 'attachment; filename="invoice-INV-21.pdf"'
    assert anonymous.get(path).status_code == 401
    assert other.get(path).status_code == 404
    assert admin.get(path, params={"disposition": "unexpected"}).status_code == 422


def test_partial_invoices_show_their_own_amount_not_load_revenue(financial_clients):
    (admin, _, _, _), _, _, _, delivered, _, _, _ = financial_clients
    first = create_invoice(admin, delivered.id, amount="400").json()
    second = create_invoice(admin, delivered.id, amount="600").json()
    text = pdf_text(admin.get(f"/api/v1/invoices/{first['id']}/pdf"))
    assert "USD 400.00" in text
    assert "USD 1,400.00" not in text
    assert "USD 600.00" not in text
    assert admin.get(f"/api/v1/invoices/{second['id']}/pdf").status_code == 200


def test_invoice_pdf_uses_live_payment_balance_and_paid_status(financial_clients):
    (admin, _, _, _), _, _, _, delivered, _, _, _ = financial_clients
    created = create_invoice(admin, delivered.id, amount="100").json()
    path = f"/api/v1/invoices/{created['id']}/pdf"
    assert "USD 100.00" in pdf_text(admin.get(path))

    assert create_payment(admin, created["id"], amount="25").status_code == 201
    partial = pdf_text(admin.get(path))
    assert "USD 25.00" in partial
    assert "USD 75.00" in partial
    assert "partially paid" in partial.casefold()

    assert create_payment(admin, created["id"], amount="75").status_code == 201
    paid = pdf_text(admin.get(path))
    assert "USD 100.00" in paid
    assert "USD 0.00" in paid
    assert "Paid" in paid


def test_overdue_disputed_and_void_invoice_pdf_states(financial_clients):
    (admin, _, _, _), _, _, _, delivered, _, _, _ = financial_clients
    overdue = create_invoice(
        admin, delivered.id, amount="100", number=uuid4().hex,
        issue_date="2020-01-01", due_date="2020-02-01", is_disputed=True,
    ).json()
    overdue_text = pdf_text(admin.get(f"/api/v1/invoices/{overdue['id']}/pdf"))
    assert "OVERDUE" in overdue_text
    assert "DISPUTED" in overdue_text

    voidable = create_invoice(admin, delivered.id, amount="100").json()
    path = f"/api/v1/invoices/{voidable['id']}"
    assert admin.post(f"{path}/void").status_code == 200
    assert admin.post(f"{path}/void").status_code == 200
    detail = admin.get(path).json()
    assert detail["amount"] == "100.00"
    assert detail["outstanding_balance"] == "0.00"
    assert detail["is_overdue"] is False
    assert create_payment(admin, voidable["id"]).status_code == 409
    void_text = pdf_text(admin.get(f"{path}/pdf"))
    assert "VOID" in void_text
    assert "USD 100.00" in void_text
    assert "USD 0.00" in void_text


def test_pdf_uses_issuance_snapshot_and_escapes_long_markup_text(financial_clients):
    (admin, _, _, _), _, organizations, _, delivered, _, _, _ = financial_clients
    organization = organizations[0]
    customer = object_session(delivered).get(Customer, delivered.customer_id)
    organization.name = "Original Carrier & <Express>"
    organization.address = "41 Long Road " * 900
    customer.company_name = 'Broker <script>alert("x")</script> & Co'
    customer.billing_address = "88 Billing Avenue " * 900
    delivered.pickup_address = "Old Pickup <Dock> & Yard"
    delivered.delivery_address = "Old Destination"
    object_session(delivered).flush()

    created = create_invoice(admin, delivered.id, amount="250").json()
    organization.name = "Changed Carrier"
    customer.company_name = "Changed Broker"
    delivered.pickup_address = "Changed Pickup"
    object_session(delivered).flush()

    response = admin.get(f"/api/v1/invoices/{created['id']}/pdf")
    text = pdf_text(response)
    assert response.status_code == 200
    assert len(PdfReader(BytesIO(response.content)).pages) > 1
    assert "Original Carrier & <Express>" in text
    assert 'Broker <script>alert("x")</script> & Co' in text
    assert "Old Pickup <Dock> & Yard" in text
    assert "Changed Carrier" not in text
    assert "Changed Broker" not in text
    assert "Changed Pickup" not in text


def test_shipment_dates_use_the_invoice_snapshot_timezone(financial_clients):
    clients, _, organizations, _, delivered, _, _, _ = financial_clients
    admin = clients[0]
    organization = organizations[0]
    organization.timezone = "America/Los_Angeles"
    delivered.pickup_at = datetime(2026, 1, 2, 1, 30, tzinfo=timezone.utc)
    delivered.delivery_at = datetime(2026, 1, 2, 1, 30, tzinfo=timezone.utc)
    delivered.actual_delivery_at = datetime(2026, 1, 2, 1, 30, tzinfo=timezone.utc)
    object_session(delivered).flush()

    created = create_invoice(admin, delivered.id, amount="250").json()
    organization.timezone = "America/New_York"
    object_session(delivered).flush()

    text = pdf_text(admin.get(f"/api/v1/invoices/{created['id']}/pdf"))
    assert "Pickup date: Jan 1, 2026" in text
    assert "Scheduled delivery: Jan 1, 2026" in text
    assert "Actual delivery: Jan 1, 2026" in text


def test_pdf_handles_missing_optional_company_and_customer_information(financial_clients):
    (admin, _, _, _), _, organizations, _, delivered, _, _, _ = financial_clients
    organization = organizations[0]
    organization.legal_name = None
    organization.address = None
    organization.email = None
    organization.phone = None
    organization.usdot_number = None
    organization.mc_number = None
    customer = object_session(delivered).get(Customer, delivered.customer_id)
    customer.billing_address = None
    customer.email = None
    customer.contact_name = None
    customer.phone = None
    customer.usdot_number = None
    customer.mc_number = None
    object_session(delivered).flush()

    created = create_invoice(admin, delivered.id).json()
    response = admin.get(f"/api/v1/invoices/{created['id']}/pdf")
    assert response.status_code == 200
    assert "Fictional finance A" in pdf_text(response)
