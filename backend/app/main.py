
import logging

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.csrf import CSRFMiddleware
from app.core.exceptions import validation_exception_handler
from app.db.session import engine


logger = logging.getLogger(__name__)

is_production = settings.APP_ENV == "production"


app = FastAPI(
    title="VibeTech Fleet API",
    description="Fleet operations and financial management API",
    version="0.1.0",
    docs_url=None if is_production else "/docs",
    redoc_url=None if is_production else "/redoc",
    openapi_url=None if is_production else "/openapi.json",
)


app.add_middleware(CSRFMiddleware)

app.add_exception_handler(
    RequestValidationError,
    validation_exception_handler,
)

app.include_router(api_router)


@app.get("/")
def root():
    return {
        "name": "VibeTech Fleet API",
        "version": "0.1.0",
        "status": "running",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "vibetech-fleet-backend",
    }


@app.get("/ready")
def readiness_check():

    try:

        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "ready",
            "database": "connected",
        }

    except SQLAlchemyError:

        logger.error("Database readiness check failed")

        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        )
