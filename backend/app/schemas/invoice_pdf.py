from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict


class InvoiceCompanySnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    timezone: str = "UTC"
    legal_name: str | None = None
    address: str | None = None
    email: str | None = None
    phone: str | None = None
    usdot_number: str | None = None
    mc_number: str | None = None


class InvoiceCustomerSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_name: str
    billing_address: str | None = None
    email: str | None = None
    contact_name: str | None = None
    phone: str | None = None
    usdot_number: str | None = None
    mc_number: str | None = None


class InvoiceShipmentSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    load_number: str
    broker_load_number: str | None = None
    pickup_address: str
    delivery_address: str
    pickup_at: AwareDatetime | None = None
    delivery_at: AwareDatetime | None = None
    actual_delivery_at: AwareDatetime | None = None
    commodity: str | None = None
    weight_lbs: Decimal | None = None
    equipment_type: str | None = None
    rc_reference: str | None = None


class InvoiceBillingSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Literal[1]
    source: Literal["invoice_created", "migration_current_records"]
    company: InvoiceCompanySnapshot
    customer: InvoiceCustomerSnapshot
    shipment: InvoiceShipmentSnapshot
