import logging
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field

from app.models.organization import Organization


PositiveMoney = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2, allow_inf_nan=False)]
logger = logging.getLogger(__name__)


def business_date(organization: Organization) -> date:
    try:
        zone = ZoneInfo(organization.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        logger.warning("Invalid organization timezone; using UTC")
        zone = timezone.utc
    return datetime.now(zone).date()
