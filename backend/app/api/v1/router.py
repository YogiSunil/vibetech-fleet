
from fastapi import APIRouter

from app.api.v1.endpoints import auth, customers, loads, trucks


api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.router)
api_router.include_router(customers.router)
api_router.include_router(loads.router)
api_router.include_router(trucks.router)
