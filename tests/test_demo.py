"""Demo: judges create a fresh failed delivery in our own sandbox and chat with the agent. Capped per day and per chat."""
import pytest
from fastapi.testclient import TestClient

from app import chat, db, demo
from app.main import app
from tests.test_chat import send, view
from tests.test_flows import fake  # noqa: F401  (fixture)

client = TestClient(app)


@pytest.fixture
def sandbox(monkeypatch, fake):
    monkeypatch.setenv("TMS_API_KEY", fake.key)  # our own sandbox tenant
    return fake


def new_demo(reason="CUSTOMER_NOT_REACHABLE", language="en"):
    r = client.post("/api/demo/conversations", json={"reason_code": reason, "language": language})
    assert r.status_code == 200, r.text
    return r.json()["conversation_id"]


def source(cid):
    with db.connect() as conn:
        return conn.execute("SELECT source FROM conversations WHERE id = %s", (cid,)).fetchone()[0]


def test_demo_creates_a_sandbox_ndr_and_opens_the_chat(sandbox):
    cid = new_demo("COD_NOT_READY", "ta")
    assert sandbox.sandbox_created[-1]["reason_code"] == "COD_NOT_READY" and sandbox.sandbox_created[-1]["language"] == "ta"
    chat_ = view(cid)
    assert chat_["language"] == "ta" and chat_["state"] == "contacted" and len(chat_["messages"]) == 1
    assert source(cid) == "demo"


def test_hinglish_demo_chats_in_hinglish(sandbox):
    cid = new_demo(language="hinglish")
    assert view(cid)["language"] == "hinglish" and view(cid)["quick_replies"][0]["value"] == "Kal subah"
    assert sandbox.sandbox_created[-1]["language"] == "hi"  # the sandbox has no Hinglish


def test_demo_still_works_after_an_earlier_demo_customer_sent_stop(sandbox):
    send(new_demo(), "STOP")  # every sandbox demo customer shares one phone number
    chat_ = view(new_demo())
    assert chat_["state"] == "contacted" and len(chat_["messages"]) == 1


def test_daily_demo_limit(sandbox, monkeypatch):
    monkeypatch.setattr(demo, "DAILY_LIMIT", 2)
    with db.connect() as conn:  # earlier days don't count
        conn.execute("UPDATE conversations SET created_at = now() - interval '2 days' WHERE source = 'demo'")
    new_demo(), new_demo()
    r = client.post("/api/demo/conversations", json={"reason_code": "CUSTOMER_NOT_REACHABLE", "language": "en"})
    assert r.status_code == 429 and r.json()["error"]["code"] == "DEMO_LIMIT"
    assert len(sandbox.sandbox_created) == 2  # refused before touching the sandbox


def test_demo_needs_our_sandbox_key(fake, monkeypatch):
    monkeypatch.delenv("TMS_API_KEY", raising=False)
    r = client.post("/api/demo/conversations", json={"reason_code": "CUSTOMER_NOT_REACHABLE", "language": "en"})
    assert r.status_code == 503 and fake.sandbox_created == []


def test_demo_input_is_checked(sandbox):
    for body in ({"reason_code": "SOMETHING_ELSE", "language": "en"}, {"reason_code": "COD_NOT_READY", "language": "fr"}):
        assert client.post("/api/demo/conversations", json=body).status_code == 422
    assert sandbox.sandbox_created == []


def test_demo_info_shows_the_ops_passcode(monkeypatch):
    monkeypatch.setenv("OPS_PASSWORD", "judges-welcome-42")
    assert client.get("/api/demo/info").json() == {"ops_passcode": "judges-welcome-42"}


def test_a_chat_takes_at_most_so_many_customer_messages(sandbox, monkeypatch):
    monkeypatch.setattr(chat, "MAX_CUSTOMER_MESSAGES", 2)
    cid = new_demo()
    send(cid, "hello"), send(cid, "hello again")
    r = client.post(f"/api/chat/{cid}/messages", json={"text": "and again"})
    assert r.status_code == 429 and r.json()["error"]["code"] == "TOO_MANY_MESSAGES"
    assert [m["sender"] for m in view(cid)["messages"]].count("customer") == 2
