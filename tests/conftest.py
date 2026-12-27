import os
from urllib.parse import urlparse

import psycopg
import pytest

TEST_DB = "ndr_test"


@pytest.fixture(scope="session", autouse=True)
def test_database():
    """Recreate an empty test database next to the dev one, and point the app at it."""
    url = os.environ["DATABASE_URL"]
    # Tests drop and recreate a database: refuse anything that is not local.
    assert urlparse(url).hostname in ("127.0.0.1", "localhost"), "tests only run against a local database"
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {TEST_DB}")
    os.environ["DATABASE_URL"] = url.rsplit("/", 1)[0] + "/" + TEST_DB
    os.environ["APP_SECRET"] = "test-secret-not-for-production"
    from app import db

    db.migrate()
    yield


@pytest.fixture(autouse=True)
def no_real_model(monkeypatch):
    """Tests never call the real model, even when .env holds a key; test_llm sets a fake one."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
