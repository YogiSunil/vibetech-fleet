import logging
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError, OperationalError

from app.db.errors import database_operation
from app.services.truck_service import _commit_or_conflict


class FakeDatabase:
    def __init__(self, error):
        self.error = error
        self.rollbacks = 0

    def commit(self):
        raise self.error

    def rollback(self):
        self.rollbacks += 1


class DriverError(Exception):
    def __init__(self, constraint):
        self.diag = SimpleNamespace(constraint_name=constraint, table_name="trucks")


@pytest.mark.parametrize(
    "constraint,expected",
    [
        ("uq_trucks_organization_unit_number", 409),
        ("ck_trucks_payload_not_over_gvwr", 422),
        ("unexpected_constraint", 500),
        (None, 500),
    ],
)
def test_integrity_errors_are_mapped_and_rolled_back(constraint, expected, caplog):
    error = IntegrityError("secret SQL", {"password": "secret"}, DriverError(constraint))
    db = FakeDatabase(error)
    with caplog.at_level(logging.ERROR), pytest.raises(HTTPException) as result:
        _commit_or_conflict(db)
    assert result.value.status_code == expected
    assert db.rollbacks == 1
    assert "secret" not in result.value.detail
    assert "secret" not in caplog.text


def test_other_database_errors_are_safe_and_rolled_back(caplog):
    db = FakeDatabase(None)

    @database_operation
    def operation(db):
        raise OperationalError("secret SQL", {"password": "secret"}, Exception("secret"))

    with caplog.at_level(logging.ERROR), pytest.raises(HTTPException) as result:
        operation(db)
    assert result.value.status_code == 500
    assert db.rollbacks == 1
    assert "secret" not in result.value.detail
    assert "secret" not in caplog.text
