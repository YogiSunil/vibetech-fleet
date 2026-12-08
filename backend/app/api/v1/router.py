
from fastapi import APIRouter

from app.api.v1.endpoints import auth, customers, expenses, invoices, loads, payments, trucks


api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.router)
api_router.include_router(customers.router)
api_router.include_router(expenses.router)
api_router.include_router(invoices.router)
api_router.include_router(loads.router)
api_router.include_router(payments.router)
api_router.include_router(trucks.router)
