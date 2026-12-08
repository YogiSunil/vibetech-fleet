from fastapi import APIRouter

from app.api.dependencies import CurrentAuth, DatabaseSession
from app.schemas.rate import RateRequest, RateResponse
from app.services.rate_service import calculate_rate


router = APIRouter(prefix="/rate-calculator", tags=["Rate Calculator"])


@router.post("/calculate", response_model=RateResponse)
def post_calculation(data: RateRequest, auth: CurrentAuth, db: DatabaseSession) -> RateResponse:
    return calculate_rate(db, auth.organization.id, auth.organization.currency, data)
