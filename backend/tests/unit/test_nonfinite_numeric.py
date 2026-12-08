from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.expense import ExpenseCreate
from app.schemas.invoice import InvoiceCreate
from app.schemas.load import LoadCreate
from app.schemas.payment import PaymentCreate
from app.schemas.truck import TruckCreate


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
@pytest.mark.parametrize("field", [
    "freight_rate", "additional_charges", "loaded_miles", "deadhead_miles",
    "repositioning_miles", "weight_lbs", "temperature_min_f", "temperature_max_f",
])
def test_load_schema_rejects_nonfinite_values(field, value):
    fields = {
        "customer_id": uuid4(), "load_number": "TEST", "pickup_address": "Origin",
        "delivery_address": "Destination", "freight_rate": "100",
    }
    fields[field] = Decimal(value)
    with pytest.raises(ValidationError):
        LoadCreate.model_validate(fields)


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
@pytest.mark.parametrize("field", [
    "average_mpg", "fixed_cost_per_day", "maintenance_cost_per_mile", "driver_pay_rate",
])
def test_truck_schema_rejects_nonfinite_values(field, value):
    fields = {"unit_number": "TEST", "make": "Example", "model": "Example", "year": 2024, "equipment_type": "other", field: Decimal(value)}
    with pytest.raises(ValidationError):
        TruckCreate.model_validate(fields)


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
@pytest.mark.parametrize("kind", ["invoice", "payment", "expense"])
def test_financial_schema_rejects_nonfinite_amount(kind, value):
    amount = Decimal(value)
    with pytest.raises(ValidationError):
        if kind == "invoice":
            InvoiceCreate(load_id=uuid4(), invoice_number="TEST", issue_date=date(2026, 1, 1), due_date=date(2026, 1, 1), amount=amount)
        elif kind == "payment":
            PaymentCreate(amount=amount, payment_date=date(2026, 1, 1), payment_method="cash", idempotency_key=uuid4())
        else:
            ExpenseCreate(amount=amount, expense_date=date(2026, 1, 1), category="diesel", financial_classification="operating")
