import os
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import URL, make_url


test_database_url = os.getenv("TEST_DATABASE_URL")
if test_database_url and os.getenv("ALLOW_TEST_DATABASE_RESET") != "1":
    raise RuntimeError(
        "PostgreSQL tests drop and recreate tables. Set "
        "ALLOW_TEST_DATABASE_RESET=1 only for a dedicated test database, "
        "or unset TEST_DATABASE_URL to use the isolated in-memory SQLite test."
    )
if not test_database_url:
    test_database_url = "sqlite+pysqlite:///:memory:"

try:
    parsed_test_url = make_url(test_database_url)
    configured_database_url = os.getenv("DATABASE_URL")
    parsed_configured_url = (
        make_url(configured_database_url) if configured_database_url else None
    )
except (TypeError, ValueError):
    raise RuntimeError(
        "A database URL in .env is invalid. Check its format without sharing "
        "its value."
    ) from None

if (
    parsed_test_url.drivername.startswith("postgresql")
    and parsed_configured_url is not None
    and parsed_test_url.database == parsed_configured_url.database
    and parsed_test_url.host == parsed_configured_url.host
    and parsed_test_url.port == parsed_configured_url.port
):
    raise RuntimeError(
        "TEST_DATABASE_URL must point to a different database from "
        "DATABASE_URL. Tests will not run against the normal database."
    )

os.environ["DATABASE_URL"] = test_database_url

from app.database import Base, engine, get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def reset_test_tables() -> Generator[None, None, None]:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    monkeypatch.setenv("APP_PASSWORD", "test-only-app-password")
    with TestClient(app) as test_client:
        test_client.headers["Authorization"] = "Bearer test-only-app-password"
        yield test_client
