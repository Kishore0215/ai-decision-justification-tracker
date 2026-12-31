import os
from collections.abc import Generator
from pathlib import Path

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy.engine import URL, make_url


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

test_database_url = os.getenv("TEST_DATABASE_URL")
if not test_database_url:
    raise RuntimeError(
        "TEST_DATABASE_URL is missing. Add a separate test database URL "
        "to the project-root .env file."
    )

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

if not parsed_test_url.drivername.startswith("postgresql"):
    raise RuntimeError("TEST_DATABASE_URL must use PostgreSQL.")

if (
    parsed_configured_url is not None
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
def client() -> Generator[TestClient, None, None]:
    with TestClient(app) as test_client:
        yield test_client
