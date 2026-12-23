"""The per-key limit lives in Postgres so every Vercel instance shares it."""
import uuid

from app import db
from app.tms.ratelimit import LIMIT, take_slot


def fresh_key():
    return "k-" + uuid.uuid4().hex


def test_allows_thirty_calls_then_asks_to_wait():
    key = fresh_key()
    with db.connect() as conn:
        assert [take_slot(conn, key) for _ in range(30)] == [0] * 30
        wait = take_slot(conn, key)
    assert LIMIT == 30
    assert 0 < wait <= 60


def test_keys_have_separate_limits():
    a, b = fresh_key(), fresh_key()
    with db.connect() as conn:
        for _ in range(30):
            take_slot(conn, a)
        assert take_slot(conn, b) == 0


def test_calls_older_than_a_minute_free_their_slot():
    key = fresh_key()
    with db.connect() as conn:
        for _ in range(30):
            take_slot(conn, key)
        conn.execute("UPDATE tms_calls SET at = at - interval '61 seconds'")
        assert take_slot(conn, key) == 0


def test_the_raw_key_is_never_stored():
    key = fresh_key()
    with db.connect() as conn:
        take_slot(conn, key)
        stored = conn.execute("SELECT key_hash FROM tms_calls").fetchall()
    assert all(key not in row[0] for row in stored)


def test_client_waits_for_a_slot_before_calling(monkeypatch):
    import httpx2
    from app.tms import TMS

    key = fresh_key()
    with db.connect() as conn:
        for _ in range(30):
            take_slot(conn, key)
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        with db.connect() as conn:  # time "passes": the old calls fall out of the window
            conn.execute("UPDATE tms_calls SET at = at - interval '61 seconds'")

    calls = []
    transport = httpx2.MockTransport(lambda r: calls.append(r) or httpx2.Response(200, json={"pincode": "411021", "valid": True, "serviceable": True}))
    TMS("https://tms.test", key, transport=transport, sleep=sleep).check_pincode("411021")
    assert len(slept) == 1 and slept[0] > 0
    assert len(calls) == 1
