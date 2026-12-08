from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.customer import CustomerCreate, CustomerUpdate
from app.schemas.load import LoadCreate, LoadData, LoadUpdate


def load_data(**changes):
    values = {
        "customer_id": uuid4(),
        "load_number": " load 01 ",
        "pickup_address": "Origin",
        "delivery_address": "Destination",
        "freight_rate": "100.00",
    }
    values.update(changes)
    return values


@pytest.mark.parametrize("changes", [
    {"company_name": " "}, {"customer_type": "invalid"}, {"email": "not-email"},
    {"payment_terms_days": -1}, {"organization_id": str(uuid4())},
])
def test_invalid_customer(changes):
    values = {"company_name": "Test", "customer_type": "broker"}
    values.update(changes)
    with pytest.raises(ValidationError):
        CustomerCreate.model_validate(values)


def test_customer_patch_tracks_omission_and_null():
    assert CustomerUpdate(email=None).model_dump(exclude_unset=True) == {"email": None}
    assert CustomerUpdate(phone="+1 (555) 010-0000").model_dump(exclude_unset=True) == {"phone": "+1 (555) 010-0000"}


@pytest.mark.parametrize("changes", [
    {"load_number": " "}, {"pickup_address": ""}, {"freight_rate": "-1"},
    {"loaded_miles": "-0.01"}, {"weight_lbs": "0"},
    {"freight_rate": "1.001"}, {"temperature_min_f": "5", "temperature_max_f": "4"},
    {"pickup_at": "2026-01-02T00:00:00Z", "delivery_at": "2026-01-01T00:00:00Z"},
    {"pickup_at": "2026-01-01T00:00:00"}, {"status": "in_transit"},
    {"organization_id": str(uuid4())}, {"id": str(uuid4())},
])
def test_invalid_load(changes):
    with pytest.raises(ValidationError):
        LoadCreate.model_validate(load_data(**changes))


def test_load_normalization_and_decimal_precision():
    record = LoadCreate.model_validate(load_data(
        freight_rate="120.50", temperature_min_f="-15.25",
        pickup_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    ))
    assert record.load_number == "LOAD 01"
    assert record.freight_rate == Decimal("120.50")
    assert record.temperature_min_f == Decimal("-15.25")


def test_load_update_distinguishes_null_omission_and_rejects_status():
    assert LoadUpdate(notes=None).model_dump(exclude_unset=True) == {"notes": None}
    with pytest.raises(ValidationError):
        LoadUpdate(status="cancelled")
    with pytest.raises(ValidationError):
        LoadData.model_validate(load_data(status="delivered"))
