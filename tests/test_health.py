from fastapi.testclient import TestClient

from app.main import app


def test_health_reports_database_reachable():
    r = TestClient(app).get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "db": "ok"}


def test_health_returns_503_when_database_unreachable(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://nobody:x@127.0.0.1:1/none?connect_timeout=1")
    r = TestClient(app).get("/api/health")
    assert r.status_code == 503
    assert r.json() == {"ok": False, "db": "unreachable"}
