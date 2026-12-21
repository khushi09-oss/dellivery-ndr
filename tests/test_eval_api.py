"""The graders' test hooks, driven end to end against a fake TMS that loses responses on demand."""
import uuid
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app import db, workflow
from app.main import app
from app.slots import IST
from app.tms import TMS
from tests.fake_tms import BASE, FakeTMS

MON_10AM = datetime(2026, 12, 21, 10, 0, tzinfo=IST)
client = TestClient(app)


@pytest.fixture
def fake(monkeypatch):
    tms = FakeTMS(today=date(2026, 12, 21))
    monkeypatch.setenv("ENABLE_EVAL_API", "true")
    monkeypatch.setattr(workflow, "make_tms", lambda key: TMS(BASE, key, transport=tms.transport(), sleep=lambda s: None))
    monkeypatch.setattr(workflow, "now_ist", lambda: MON_10AM)
    return tms


def start(fake, awb):
    r = client.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": fake.key})
    assert r.status_code == 200, r.text
    return r.json()


def say(cid, text):
    r = client.post(f"/api/eval/conversations/{cid}/messages", json={"text": text})
    assert r.status_code == 200, r.text
    return [m["text"] for m in r.json()["messages"]]


def row(sql, *args):
    with db.connect() as conn:
        return conn.execute(sql, args).fetchone()


def state(cid):
    return row("SELECT state FROM conversations WHERE id = %s", cid)[0]


def writes(fake):
    return [r for r in fake.requests if r.method == "POST"]


def test_hooks_are_off_unless_enabled(monkeypatch):
    monkeypatch.delenv("ENABLE_EVAL_API", raising=False)
    assert client.post("/api/eval/conversations", json={"awb": "A", "tms_api_key": "k"}).status_code == 404
    assert client.post(f"/api/eval/conversations/{uuid.uuid4()}/messages", json={"text": "hi"}).status_code == 404


def test_start_reads_the_ndr_and_sends_one_opening_message(fake):
    awb = fake.add_ndr()
    body = start(fake, awb)
    assert set(body) == {"conversation_id", "messages"}
    uuid.UUID(body["conversation_id"])
    assert len(body["messages"]) == 1 and body["messages"][0]["text"]
    assert [r.url.params.get("awb") for r in fake.requests] == [awb]
    assert state(body["conversation_id"]) == "contacted"


def test_start_with_unknown_awb_is_404(fake):
    r = client.post("/api/eval/conversations", json={"awb": "NOPE", "tms_api_key": fake.key})
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"


def test_reschedule_is_written_once_and_only_after_yes(fake):
    awb = fake.add_ndr(language=None)
    cid = start(fake, awb)["conversation_id"]
    assert say(cid, "Main bahar tha, parso subah aa jaana")
    assert fake.applied == [] and state(cid) == "confirming"
    assert say(cid, "Haan sahi hai")
    assert fake.applied == [(awb, "reattempt", {"date": "2026-12-23", "slot": "morning"})]
    assert state(cid) == "resolved"


def test_tamil_customer_gets_tamil_replies_and_a_booking(fake):
    awb = fake.add_ndr(language="ta")
    cid = start(fake, awb)["conversation_id"]
    reply = say(cid, "நாளை மாலை வாருங்கள்.")
    assert any("\u0b80" <= ch <= "\u0bff" for ch in reply[0])
    say(cid, "ஆம், சரி")
    assert fake.applied == [(awb, "reattempt", {"date": "2026-12-22", "slot": "evening"})]


def test_lost_write_responses_are_retried_with_the_same_key_and_book_once(fake):
    awb = fake.add_ndr()
    cid = start(fake, awb)["conversation_id"]
    say(cid, "tomorrow evening")
    fake.lose_write_responses = 2
    say(cid, "yes")
    assert len(fake.applied) == 1
    keys = {r.headers["Idempotency-Key"] for r in writes(fake)}
    assert len(writes(fake)) == 3 and len(keys) == 1
    assert state(cid) == "resolved"


def test_write_with_no_answer_is_confirmed_from_the_shipment(fake):
    awb = fake.add_ndr()
    cid = start(fake, awb)["conversation_id"]
    say(cid, "tomorrow evening")
    fake.lose_write_responses = 5  # every attempt lands but no answer comes back
    say(cid, "yes")
    assert len(fake.applied) == 1
    assert state(cid) == "resolved"
    assert row("SELECT count(*) FROM events WHERE conversation_id = %s AND type = 'WRITE_RECONCILED'", cid)[0] == 1


def test_unverifiable_write_goes_to_ops_and_is_not_called_done(fake):
    awb = fake.add_ndr()
    cid = start(fake, awb)["conversation_id"]
    say(cid, "tomorrow evening")
    fake.fail_writes, fake.fail_reads = 5, 5
    assert say(cid, "yes")  # the customer is told something, not left hanging
    assert fake.applied == []
    assert state(cid) == "failed"
    assert row("SELECT status FROM actions WHERE conversation_id = %s", cid)[0] == "unknown"


def test_rejected_date_is_not_marked_done(fake):
    fake.today = date(2026, 12, 23)  # the TMS thinks 22 Dec is in the past
    awb = fake.add_ndr()
    cid = start(fake, awb)["conversation_id"]
    say(cid, "tomorrow evening")
    assert say(cid, "yes")
    assert fake.applied == []
    assert state(cid) == "collecting"
    assert row("SELECT status FROM actions WHERE conversation_id = %s", cid)[0] == "rejected"


def test_saying_no_writes_nothing(fake):
    awb = fake.add_ndr()
    cid = start(fake, awb)["conversation_id"]
    say(cid, "tomorrow evening")
    say(cid, "no")
    assert writes(fake) == [] and state(cid) == "collecting"


def test_changing_the_slot_before_confirming_books_the_new_choice(fake):
    awb = fake.add_ndr()
    cid = start(fake, awb)["conversation_id"]
    say(cid, "tomorrow evening")
    say(cid, "actually parso subah theek hai")
    say(cid, "yes")
    assert fake.applied == [(awb, "reattempt", {"date": "2026-12-23", "slot": "morning"})]


def test_yes_after_resolved_does_not_book_again(fake):
    awb = fake.add_ndr()
    cid = start(fake, awb)["conversation_id"]
    say(cid, "tomorrow evening")
    say(cid, "yes")
    assert say(cid, "yes")
    assert len(writes(fake)) == 1


def test_sunday_is_refused_without_writing(fake, monkeypatch):
    monkeypatch.setattr(workflow, "now_ist", lambda: datetime(2026, 12, 26, 10, 0, tzinfo=IST))  # Saturday
    fake.today = date(2026, 12, 26)
    awb = fake.add_ndr()
    cid = start(fake, awb)["conversation_id"]
    assert say(cid, "kal shaam")
    assert writes(fake) == [] and state(cid) != "confirming"


def test_day_and_slot_can_come_in_separate_messages(fake):
    awb = fake.add_ndr()
    cid = start(fake, awb)["conversation_id"]
    say(cid, "kal")
    assert state(cid) == "collecting"
    say(cid, "shaam ko")
    assert state(cid) == "confirming"


def test_tms_key_is_stored_encrypted_and_never_in_messages(fake):
    awb = fake.add_ndr()
    cid = start(fake, awb)["conversation_id"]
    say(cid, "tomorrow evening")
    stored = row("SELECT tms_key_enc FROM conversations WHERE id = %s", cid)[0]
    assert fake.key.encode() not in bytes(stored)
    texts = row("SELECT string_agg(text, ' ') FROM messages WHERE conversation_id = %s", cid)[0]
    assert fake.key not in texts


def test_full_phone_number_is_not_stored(fake):
    awb = fake.add_ndr(phone="9876543210")
    start(fake, awb)
    stored = row("SELECT row_to_json(s)::text FROM shipments s WHERE awb = %s", awb)[0]
    assert "9876543210" not in stored and "98xxxxxx10" in stored


def test_unknown_or_malformed_conversation_is_404(fake):
    assert client.post(f"/api/eval/conversations/{uuid.uuid4()}/messages", json={"text": "hi"}).status_code == 404
    assert client.post("/api/eval/conversations/not-a-uuid/messages", json={"text": "hi"}).status_code == 404


def test_oversized_message_is_rejected(fake):
    awb = fake.add_ndr()
    cid = start(fake, awb)["conversation_id"]
    r = client.post(f"/api/eval/conversations/{cid}/messages", json={"text": "a" * 2001})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "INVALID_INPUT"


@pytest.mark.parametrize("awb", ["../v1/sandbox/tenants", "DLV 1", "DLV1?x=1", "a" * 65])
def test_awb_with_unexpected_characters_is_rejected(fake, awb):
    r = client.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": fake.key})
    assert r.status_code == 422
    assert fake.requests == []


def test_ndr_without_a_phone_number_still_starts(fake):
    awb = fake.add_ndr(phone=None)
    start(fake, awb)
    assert row("SELECT phone_masked, phone_hash FROM shipments WHERE awb = %s", awb) == (None, None)
