import logging
from functools import wraps
from typing import Callable, Concatenate, ParamSpec, TypeVar

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


logger = logging.getLogger(__name__)
P = ParamSpec("P")
R = TypeVar("R")


def database_operation(
    function: Callable[Concatenate[Session, P], R],
) -> Callable[Concatenate[Session, P], R]:
    @wraps(function)
    def wrapped(db: Session, *args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return function(db, *args, **kwargs)
        except SQLAlchemyError as exc:
            db.rollback()
            logger.error("Database operation failed (%s)", type(exc).__name__)
            raise HTTPException(
                status_code=500, detail="Database operation failed"
            ) from None

    return wrapped
