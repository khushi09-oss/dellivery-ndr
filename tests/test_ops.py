"""Ops console API: passcode login, list, detail, takeover, hand back, desk messages, and view-only test chats."""
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from app import db, vault, workflow
from app.main import app
from tests.test_eval_api import row, say, start, state
from tests.test_flows import fake  # noqa: F401  (fixture)

PASSCODE = "open-sesame-123"


@pytest.fixture
def ops(monkeypatch, fake):
    monkeypatch.setenv("OPS_PASSWORD", PASSCODE)
    c = TestClient(app, base_url="https://testserver")  # the session cookie is Secure
    assert c.post("/api/ops/login", json={"passcode": PASSCODE}).status_code == 204
    return c


def live_chat(fake, reason="CUSTOMER_NOT_REACHABLE"):
    """A conversation that did not come from the graders' hooks (the demo and live paths create these)."""
    awb = fake.add_ndr(reason=reason)
    cid, _ = workflow.start(awb, fake.key, source="live")
    return cid


def eval_chat(fake):
    return start(fake, fake.add_ndr())["conversation_id"]


# Login

def test_wrong_passcode_is_refused(monkeypatch):
    monkeypatch.setenv("OPS_PASSWORD", PASSCODE)
    c = TestClient(app, base_url="https://testserver")
    r = c.post("/api/ops/login", json={"passcode": "guess"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHORIZED"
    assert c.get("/api/ops/conversations").status_code == 401


def test_no_one_can_log_in_when_no_passcode_is_set(monkeypatch):
    monkeypatch.setenv("OPS_PASSWORD", "")
    c = TestClient(app, base_url="https://testserver")
    assert c.post("/api/ops/login", json={"passcode": "anything"}).status_code == 401
    signed_with_nothing = vault.ops_session("", int(time.time()) + 3600)
    c = TestClient(app, base_url="https://testserver", cookies={"ops_session": signed_with_nothing})
    assert c.get("/api/ops/conversations").status_code == 401


def test_session_cookie_is_httponly_secure_strict(monkeypatch):
    monkeypatch.setenv("OPS_PASSWORD", PASSCODE)
    r = TestClient(app, base_url="https://testserver").post("/api/ops/login", json={"passcode": PASSCODE})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=strict" in cookie and "path=/api/ops" in cookie


def test_forged_cookie_is_refused(monkeypatch):
    monkeypatch.setenv("OPS_PASSWORD", PASSCODE)
    c = TestClient(app, base_url="https://testserver", cookies={"ops_session": f"{int(time.time()) + 3600}.abc"})
    assert c.get("/api/ops/conversations").status_code == 401


def test_session_expires(monkeypatch):
    monkeypatch.setenv("OPS_PASSWORD", PASSCODE)
    expired = vault.ops_session(PASSCODE, int(time.time()) - 1)  # correctly signed, but out of date
    c = TestClient(app, base_url="https://testserver", cookies={"ops_session": expired})
    assert c.get("/api/ops/conversations").status_code == 401


def test_changing_the_passcode_ends_old_sessions(ops, monkeypatch):
    monkeypatch.setenv("OPS_PASSWORD", "a-new-passcode")
    assert ops.get("/api/ops/conversations").status_code == 401


# List and detail

def test_list_marks_test_chats_view_only(ops, fake):
    e, live = eval_chat(fake), live_chat(fake)
    items = {i["conversation_id"]: i for i in ops.get("/api/ops/conversations").json()["items"]}
    assert (items[e]["source"], items[e]["read_only"]) == ("eval", True)
    assert (items[live]["source"], items[live]["read_only"]) == ("live", False)
    assert "phone" not in items[e] and items[e]["phone_masked"].count("x") == 6


def test_list_puts_chats_needing_attention_first_and_filters(ops, fake):
    stuck = eval_chat(fake)
    say(stuck, "tomorrow evening")
    fake.fail_writes = 99
    fake.fail_reads = 99
    say(stuck, "yes")  # no answer and no way to check: handed to ops
    fake.fail_reads = 0
    calm = eval_chat(fake)  # newer, but needs nothing
    items = ops.get("/api/ops/conversations").json()["items"]
    assert items[0]["conversation_id"] == stuck and items[0]["attention_reason"] == "write_unknown"
    only = ops.get("/api/ops/conversations", params={"needs_attention": "true"}).json()["items"]
    assert calm not in [i["conversation_id"] for i in only]
    assert ops.get("/api/ops/conversations", params={"state": "nonsense"}).status_code == 422


def test_detail_shows_messages_with_intent_and_timeline(ops, fake):
    cid = eval_chat(fake)
    say(cid, "tomorrow evening")
    d = ops.get(f"/api/ops/conversations/{cid}").json()
    assert d["read_only"] and d["state"] == "confirming" and d["pending"]["slot"] == "evening"
    assert [m["sender"] for m in d["messages"]] == ["agent", "customer", "agent"]
    assert d["messages"][1]["intent"].startswith("Proposed")
    assert [e["type"] for e in d["timeline"]][:2] == ["NDR_RECEIVED", "FIRST_MESSAGE_SENT"]
    assert d["shipment"]["reason_code"] == "CUSTOMER_NOT_REACHABLE"
    assert "tms_key_enc" not in str(d) and "phone_hash" not in str(d)


def test_unknown_conversation_is_404(ops):
    assert ops.get("/api/ops/conversations/00000000-0000-0000-0000-000000000000").status_code == 404
    assert ops.get("/api/ops/conversations/not-a-uuid").status_code == 404


# Desk actions

@pytest.mark.parametrize("action, body", [("takeover", None), ("handback", None), ("messages", {"text": "hi"})])
def test_test_chats_cannot_be_touched(ops, fake, action, body):
    cid = eval_chat(fake)
    r = ops.post(f"/api/ops/conversations/{cid}/{action}", json=body)
    assert r.status_code == 409 and r.json()["error"]["code"] == "CONFLICT"
    assert state(cid) == "contacted"


def test_takeover_silences_the_agent_and_handback_restores_it(ops, fake):
    cid = live_chat(fake)
    workflow.handle(cid, "tomorrow evening")
    assert ops.post(f"/api/ops/conversations/{cid}/takeover").json()["state"] == "human"
    assert workflow.handle(cid, "yes") == [] and fake.applied == []
    d = ops.post(f"/api/ops/conversations/{cid}/handback").json()
    assert d["state"] == "confirming" and d["attention_reason"] is None
    assert [e["type"] for e in d["timeline"]][-2:] == ["TAKEOVER", "HANDBACK"]


def test_desk_message_takes_over_automatically(ops, fake):
    cid = live_chat(fake)
    d = ops.post(f"/api/ops/conversations/{cid}/messages", json={"text": "Hi, this is Priya from the desk."}).json()
    assert d["state"] == "human" and d["messages"][-1]["sender"] == "desk"
    assert ops.post(f"/api/ops/conversations/{cid}/messages", json={"text": ""}).status_code == 422


def test_stop_still_works_while_the_desk_has_the_chat(ops, fake):
    cid = live_chat(fake)
    ops.post(f"/api/ops/conversations/{cid}/takeover")
    workflow.handle(cid, "STOP")
    assert state(cid) == "opted_out" and [k for _, k, _ in fake.applied] == ["opt-out"]


@pytest.mark.parametrize("customer_says", ["STOP", "You are useless idiots"])
def test_desk_cannot_message_someone_who_stopped_or_was_closed(ops, fake, customer_says):
    cid = live_chat(fake)
    workflow.handle(cid, customer_says)
    assert ops.post(f"/api/ops/conversations/{cid}/messages", json={"text": "hello?"}).status_code == 409
    assert ops.post(f"/api/ops/conversations/{cid}/takeover").status_code == 409


def test_no_takeover_while_a_write_is_in_progress(ops, fake):
    cid = live_chat(fake)
    row("UPDATE conversations SET state = 'writing' WHERE id = %s RETURNING id", cid)
    assert ops.post(f"/api/ops/conversations/{cid}/takeover").status_code == 409


# Metrics

def metrics(ops, **filters):
    r = ops.get("/api/ops/metrics", params=filters)
    assert r.status_code == 200, r.text
    return r.json()


def test_metrics_count_each_step_of_the_funnel(ops, fake):
    brand = f"Brand-{uuid.uuid4().hex[:6]}"  # only this test's conversations

    def convo(*turns, reason="CUSTOMER_NOT_REACHABLE", **ndr):
        cid, _ = workflow.start(fake.add_ndr(reason=reason, brand=brand, **ndr), fake.key, source="live")
        for t in turns:
            workflow.handle(cid, t)
        return cid

    convo()                                               # contacted, never replied
    convo("tomorrow evening", "yes")                      # rescued: re-attempt booked
    convo("I don't want it", "yes", reason="CUSTOMER_REFUSED")  # resolved by return to seller, not rescued
    convo("STOP", phone="9111100001")                     # resolved by opt-out, not rescued
    convo(phone="+91 91111 00001")                        # same phone, new shipment: never contacted
    convo("you idiots")                                   # replied, closed, not resolved
    fake.fail_writes = 99
    convo("tomorrow morning", "yes")                      # write never confirmed: ops must check, not a rescue
    fake.fail_writes = 0
    assert metrics(ops, brand=brand) == {
        "contacted": 6, "replied": 5, "resolved": 3, "rescued": 1, "rescued_pct": 1 / 6,
        "median_minutes_to_resolve": 0, "cost_inr_total": 0, "cost_per_rescue_inr": 0,
    }


def test_median_time_to_resolve_uses_rescues_and_returns(ops, fake):
    brand = f"Brand-{uuid.uuid4().hex[:6]}"
    for minutes in (10, 30, 50):
        cid, _ = workflow.start(fake.add_ndr(brand=brand), fake.key, source="live")
        workflow.handle(cid, "tomorrow evening")
        workflow.handle(cid, "yes")
        with db.connect() as conn:
            conn.execute("UPDATE conversations SET resolved_at = created_at + make_interval(mins => %s) WHERE id = %s", (minutes, cid))
    assert metrics(ops, brand=brand)["median_minutes_to_resolve"] == 30


def test_metrics_with_nothing_to_divide_by(ops):
    assert metrics(ops, brand="No such brand") == {
        "contacted": 0, "replied": 0, "resolved": 0, "rescued": 0, "rescued_pct": 0,
        "median_minutes_to_resolve": None, "cost_inr_total": 0, "cost_per_rescue_inr": None,
    }


def test_metrics_need_the_ops_login(fake):
    assert TestClient(app, base_url="https://testserver").get("/api/ops/metrics").status_code == 401
