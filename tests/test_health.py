from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_reports_database_reachable():
    r = TestClient(app).get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "db": "ok"}


def test_health_returns_503_when_database_unreachable(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://nobody:x@127.0.0.1:1/none?connect_timeout=1")
    r = TestClient(app).get("/api/health")
    assert r.status_code == 503
    assert r.json() == {"ok": False, "db": "unreachable"}


# The website is served by the same app (and from Vercel's CDN when deployed). Needs `npm run build` in web/ first.
needs_build = pytest.mark.skipif(not Path("web/dist/index.html").exists(), reason="web/dist not built")
PAGE = {"accept": "text/html"}  # what a browser sends when it opens a link


@needs_build
@pytest.mark.parametrize("path", ["/", "/chat/0b0e7c1a-9c3e-4f43-9a55-1d4c2b0e8f11", "/console"])
def test_opening_a_page_link_gives_the_website(path):
    r = client.get(path, headers=PAGE)
    assert r.status_code == 200 and r.text == Path("web/dist/index.html").read_text(encoding="utf-8")


@needs_build
def test_website_files_are_served():
    assert client.get("/logo.svg").status_code == 200


@needs_build
def test_missing_script_file_is_a_404_not_the_website():
    # A tab left open across a deploy asks for an old hashed bundle; it must fail cleanly, not get HTML.
    assert client.get("/assets/old-1234.js", headers={"accept": "*/*"}).status_code == 404


def test_unknown_api_address_stays_a_json_error_not_the_website():
    r = client.get("/api/nope", headers=PAGE)
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


def test_connections_never_use_prepared_statements():
    # Neon's pooled address hands one server connection to many clients; named prepared statements can collide.
    from app import db
    with db.connect() as conn:
        assert conn.prepare_threshold is None
