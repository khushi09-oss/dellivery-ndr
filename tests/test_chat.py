"""Customer chat API: what the customer sees, and sending a message (or a quick-reply button) to the agent."""
import uuid

from fastapi.testclient import TestClient

from app.main import app
from tests.test_eval_api import start
from tests.test_flows import fake  # noqa: F401  (fixture)
from tests.test_ops import live_chat

client = TestClient(app)


def view(cid):
    r = client.get(f"/api/chat/{cid}")
    assert r.status_code == 200, r.text
    return r.json()


def send(cid, text):
    r = client.post(f"/api/chat/{cid}/messages", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()


def test_chat_shows_the_opener_and_first_buttons(fake):
    cid = live_chat(fake)
    chat = view(cid)
    assert chat["conversation_id"] == cid and chat["brand"] == "Wakefit" and chat["language"] == "en"
    assert chat["state"] == "contacted" and chat["pending"] is None
    assert [m["sender"] for m in chat["messages"]] == ["agent"]
    assert set(chat["messages"][0]) == {"id", "sender", "text", "at"}  # no intent: that is for ops only
    assert len(chat["quick_replies"]) == 3


def test_tapping_buttons_books_a_reattempt(fake):
    cid = live_chat(fake)
    chat = send(cid, view(cid)["quick_replies"][0]["value"])
    assert chat["state"] == "confirming"
    assert chat["pending"] == {"type": "reattempt", "date": "2026-12-22", "slot": "morning"}
    assert chat["messages"][-2]["sender"] == "customer" and chat["messages"][-1]["sender"] == "agent"
    chat = send(cid, chat["quick_replies"][0]["value"])  # [0] = yes
    assert chat["state"] == "resolved" and chat["quick_replies"] is None
    assert [a for _, a, _ in fake.applied] == ["reattempt"]


def test_buttons_and_booking_use_the_same_clock(fake, monkeypatch):
    # On a Saturday the first button is Monday (never Sunday), and tapping it must book Monday.
    # slots.now_ist is set to a different day on purpose: the chat must not read a second clock.
    from datetime import datetime

    from app import slots, workflow
    monkeypatch.setattr(workflow, "now_ist", lambda: datetime(2026, 12, 26, 10, 0, tzinfo=slots.IST))  # Saturday
    monkeypatch.setattr(slots, "now_ist", lambda: datetime(2026, 12, 21, 10, 0, tzinfo=slots.IST))  # Monday
    cid = live_chat(fake)
    button = view(cid)["quick_replies"][0]
    assert button["label"] == "Day after tomorrow morning"
    assert send(cid, button["value"])["pending"] == {"type": "reattempt", "date": "2026-12-28", "slot": "morning"}

def test_change_button_reopens_the_question(fake):
    cid = live_chat(fake)
    chat = send(cid, view(cid)["quick_replies"][0]["value"])
    chat = send(cid, chat["quick_replies"][1]["value"])  # [1] = change
    assert chat["state"] == "collecting" and chat["pending"] is None and fake.applied == []


def test_return_reason_stays_internal(fake):
    cid = live_chat(fake, reason="CUSTOMER_REFUSED")
    chat = send(cid, "I don't want it any more")
    assert chat["state"] == "confirming" and chat["pending"] == {"type": "rto"}


def test_buttons_follow_the_chat_language(fake):
    awb = fake.add_ndr(language="hi")
    from app import workflow
    cid, _ = workflow.start(awb, fake.key, source="demo")
    chat = view(cid)
    assert chat["language"] == "hi" and chat["quick_replies"][0]["value"] == "कल सुबह"


def test_unknown_or_malformed_chat_link_is_404(fake):
    for cid in (uuid.uuid4(), "not-a-uuid"):
        for r in (client.get(f"/api/chat/{cid}"), client.post(f"/api/chat/{cid}/messages", json={"text": "hi"})):
            assert r.status_code == 404 and r.json()["error"]["message"] == "No such shipment or conversation"


def test_test_chats_can_be_viewed_but_not_written_to(fake):
    cid = start(fake, fake.add_ndr())["conversation_id"]
    assert view(cid)["state"] == "contacted"
    r = client.post(f"/api/chat/{cid}/messages", json={"text": "kal subah"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "CONFLICT"
    assert len(view(cid)["messages"]) == 1


def test_empty_or_huge_message_is_refused(fake):
    cid = live_chat(fake)
    for text in ("", "x" * 2001):
        assert client.post(f"/api/chat/{cid}/messages", json={"text": text}).status_code == 422


def test_no_buttons_while_an_address_is_half_typed(fake):
    cid = live_chat(fake)  # a re-attempt chat, where the customer starts giving a new address instead
    chat = send(cid, "my pincode is 400013")
    assert chat["state"] == "collecting" and chat["quick_replies"] is None
