"""The 5-minute job: start chats for new failed deliveries, one reminder, hand silent chats to the desk, retry opt-outs."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import db, jobs, ops, workflow
from app.main import app
from tests.test_flows import fake  # noqa: F401  (fixture)
from tests.test_ops import live_chat

client = TestClient(app)


@pytest.fixture
def sandbox(monkeypatch, fake):
    monkeypatch.setenv("TMS_API_KEY", fake.key)  # the job reads our own sandbox tenant
    return fake


def ago(**delta) -> str:
    return (datetime.now(timezone.utc) - timedelta(**delta)).isoformat().replace("+00:00", "Z")


def age(cid, hours):
    """Pretend this chat happened `hours` earlier."""
    with db.connect() as conn:
        conn.execute("UPDATE messages SET at = at - make_interval(hours => %s) WHERE conversation_id = %s", (hours, cid))
        conn.execute("""UPDATE conversations SET created_at = created_at - make_interval(hours => %s),
                            reminded_at = reminded_at - make_interval(hours => %s) WHERE id = %s""", (hours, hours, cid))


def chat_for(awb):
    with db.connect() as conn:
        rows = conn.execute("SELECT id::text, source FROM conversations WHERE awb = %s", (awb,)).fetchall()
    return rows


def agent_texts(cid):
    with db.connect() as conn:
        return [r[0] for r in conn.execute(
            "SELECT text FROM messages WHERE conversation_id = %s AND sender = 'agent' ORDER BY id", (cid,))]


def attention(cid):
    return next(r["attention_reason"] for r in ops.conversations() if r["conversation_id"] == cid)


# Starting chats from the TMS feed

def test_new_failed_delivery_gets_a_live_chat_once(sandbox):
    awb = sandbox.add_ndr(attempted_at=ago(minutes=10))
    jobs.run()
    jobs.run()
    [(cid, source)] = chat_for(awb)
    assert source == "live" and len(agent_texts(cid)) == 1


def test_failed_deliveries_older_than_a_day_are_left_alone(sandbox):
    awb = sandbox.add_ndr(attempted_at=ago(hours=25))
    jobs.run()
    assert chat_for(awb) == []


def test_delivery_that_already_has_a_chat_is_not_contacted_again(sandbox):
    cid = live_chat(sandbox)  # e.g. started from the demo button
    awb = next(iter(sandbox.ndrs))
    sandbox.ndrs[awb]["attempted_at"] = ago(minutes=5)
    jobs.run()
    assert [c for c, _ in chat_for(awb)] == [cid]


def test_only_the_newest_pages_of_the_feed_are_read(sandbox):
    for _ in range(160):  # pages 1-4 of 50; the TMS lists oldest first
        sandbox.add_ndr(attempted_at=ago(days=5))
    new = sandbox.add_ndr(attempted_at=ago(minutes=1))
    jobs.run()
    pages = [int(r.url.params["page"]) for r in sandbox.requests if r.url.path == "/v1/ndr" and "page" in r.url.params]
    assert pages == [1, 4, 3]  # page 1 says how many pages there are; stop at the first page with nothing new
    assert len(chat_for(new)) == 1


def test_number_that_said_stop_is_not_messaged_by_the_job(sandbox):
    cid = live_chat(sandbox)
    workflow.handle(cid, "STOP")
    phone = next(iter(sandbox.ndrs.values()))["customer"]["phone"]
    awb = sandbox.add_ndr(attempted_at=ago(minutes=3), phone=phone)
    jobs.run()
    [(new, _)] = chat_for(awb)
    assert agent_texts(new) == []


# One reminder, then the desk

def test_one_reminder_after_two_quiet_hours_in_the_chat_language(sandbox):
    cid = live_chat(sandbox)
    with db.connect() as conn:
        conn.execute("UPDATE conversations SET language = 'hi' WHERE id = %s", (cid,))
    age(cid, 1)
    jobs.run()
    assert len(agent_texts(cid)) == 1  # not yet
    age(cid, 2)
    jobs.run()
    jobs.run()
    texts = agent_texts(cid)
    assert len(texts) == 2 and "STOP" in texts[1] and any("\u0900" <= ch <= "\u097f" for ch in texts[1])


def test_no_reminder_when_the_customer_was_the_last_to_write(sandbox):
    cid = live_chat(sandbox)
    workflow.handle(cid, "hello?")  # the agent answers, so make the customer's message the last one
    with db.connect() as conn:
        conn.execute("DELETE FROM messages WHERE id = (SELECT max(id) FROM messages WHERE conversation_id = %s)", (cid,))
    age(cid, 3)
    before = agent_texts(cid)
    jobs.run()
    assert agent_texts(cid) == before


@pytest.mark.parametrize("ending", ["STOP", "I never ordered this, return it"])
def test_finished_chats_get_no_reminder(sandbox, ending):
    cid = live_chat(sandbox)
    workflow.handle(cid, ending)
    if ending != "STOP":
        workflow.handle(cid, "yes")
    age(cid, 3)
    before = agent_texts(cid)
    jobs.run()
    assert agent_texts(cid) == before


def test_silent_after_the_reminder_goes_to_the_desk(sandbox):
    cid = live_chat(sandbox)
    age(cid, 3)
    jobs.run()  # reminder
    assert attention(cid) is None
    age(cid, 2)
    assert attention(cid) == "no_reply"
    jobs.run()
    assert len(agent_texts(cid)) == 2  # one reminder, ever
    assert cid in [r["conversation_id"] for r in ops.conversations(needs_attention=True)]


def test_an_earlier_reply_does_not_keep_a_silent_chat_off_the_desk(sandbox):
    cid = live_chat(sandbox)
    workflow.handle(cid, "hmm, let me check")
    age(cid, 3)
    jobs.run()
    age(cid, 2)
    assert attention(cid) == "no_reply"


def test_a_reply_after_the_reminder_takes_it_off_the_desk(sandbox):
    cid = live_chat(sandbox)
    age(cid, 3)
    jobs.run()
    age(cid, 2)
    workflow.handle(cid, "tomorrow morning")
    assert attention(cid) is None


# Opt-out writes the TMS did not confirm

def test_unconfirmed_opt_out_is_sent_again_with_the_same_key(sandbox):
    cid = live_chat(sandbox)
    sandbox.fail_writes = 99
    sandbox.fail_reads = 99
    workflow.handle(cid, "STOP")
    sandbox.fail_writes = sandbox.fail_reads = 0
    jobs.run()
    jobs.run()
    sends = [r for r in sandbox.requests if r.url.path.endswith("/opt-out")]
    assert len({r.headers["Idempotency-Key"] for r in sends}) == 1
    assert [a for _, a, _ in sandbox.applied] == ["opt-out"]
    with db.connect() as conn:
        assert conn.execute("SELECT status FROM actions WHERE conversation_id = %s", (cid,)).fetchone()[0] == "done"
    assert attention(cid) is None


# The protected address the timer calls

def test_job_address_needs_the_job_password(sandbox, monkeypatch):
    monkeypatch.setenv("JOB_SECRET", "s3cret-for-tests")
    assert client.post("/api/jobs/run").status_code == 401
    assert client.post("/api/jobs/run", headers={"authorization": "Bearer wrong"}).status_code == 401
    r = client.post("/api/jobs/run", headers={"authorization": "Bearer s3cret-for-tests"})
    assert r.status_code == 200 and set(r.json()) == {"started", "reminded", "opt_outs_retried", "writes_resumed"}


def test_job_address_also_lets_in_the_vercel_timer(sandbox, monkeypatch):
    # Vercel Schedules sends "Bearer <CRON_SECRET>"; the GitHub timer keeps using JOB_SECRET.
    monkeypatch.setenv("JOB_SECRET", "github-s3cret")
    monkeypatch.setenv("CRON_SECRET", "vercel-s3cret")
    assert client.post("/api/jobs/run", headers={"authorization": "Bearer vercel-s3cret"}).status_code == 200
    assert client.post("/api/jobs/run", headers={"authorization": "Bearer github-s3cret"}).status_code == 200
    assert client.post("/api/jobs/run", headers={"authorization": "Bearer wrong"}).status_code == 401


def test_job_address_is_closed_when_no_password_is_set(sandbox, monkeypatch):
    monkeypatch.delenv("JOB_SECRET", raising=False)
    monkeypatch.delenv("CRON_SECRET", raising=False)
    assert client.post("/api/jobs/run", headers={"authorization": "Bearer "}).status_code == 401
    monkeypatch.setenv("CRON_SECRET", "")
    assert client.post("/api/jobs/run", headers={"authorization": "Bearer "}).status_code == 401


def test_a_second_run_at_the_same_time_does_nothing(sandbox):
    awb = sandbox.add_ndr(attempted_at=ago(minutes=2))
    with db.connect() as conn, conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (jobs.LOCK_ID,))
        assert jobs.run() is None
    assert chat_for(awb) == []
