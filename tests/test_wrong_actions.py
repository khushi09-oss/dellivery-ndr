"""Ordinary messages that once led to the wrong action (from an outside review, 27 Dec 2026).
Each one must write nothing, or exactly what the customer asked for, and only after their yes."""
from datetime import datetime, timedelta, timezone

from app import agent, db, jobs, ops, workflow
from tests.test_eval_api import say, start, state, writes
from tests.test_flows import fake  # noqa: F401  (fixture)
from tests.test_jobs import chat_for, sandbox  # noqa: F401  (fixture)
from tests.test_ops import live_chat


def written(fake):
    return [w.url.path.rsplit("/", 1)[-1] for w in writes(fake)]


def talk(fake, reason, *turns):
    cid = start(fake, fake.add_ndr(reason=reason))["conversation_id"]
    return cid, [say(cid, t) for t in turns]


def test_a_question_about_the_return_never_confirms_it(fake):
    cid, _ = talk(fake, "CUSTOMER_REFUSED", "I never ordered this", "what? why return it? I want it")
    assert written(fake) == [] and state(cid) == "collecting"


def test_saying_return_again_is_not_a_yes(fake):
    cid, replies = talk(fake, "CUSTOMER_REFUSED", "I never ordered this", "return it")
    assert written(fake) == [] and state(cid) == "confirming"
    say(cid, "yes")
    assert written(fake) == ["rto"]


def test_a_question_is_never_a_yes(fake):
    cid, _ = talk(fake, "CUSTOMER_NOT_REACHABLE", "tomorrow evening", "ok but will the same delivery boy come?")
    assert written(fake) == [] and state(cid) == "confirming"


def test_cancelling_one_slot_for_another_is_a_reschedule(fake):
    cid, replies = talk(fake, "CUSTOMER_NOT_REACHABLE", "cancel the morning one, come tomorrow evening", "yes")
    assert written(fake) == ["reattempt"] and fake.shipments[workflow_awb(cid)]["next_attempt"]["slot"] == "evening"


def test_not_wanting_to_pay_cash_is_paying_online(fake):
    talk(fake, "COD_NOT_READY", "I don't want to pay cash, I will pay online", "yes")
    assert written(fake) == ["payment-mode"]


def test_ordered_online_is_not_paying_online(fake):
    cid, _ = talk(fake, "CUSTOMER_NOT_REACHABLE", "I ordered this online, please deliver tomorrow evening", "yes")
    assert written(fake) == ["reattempt"] and fake.shipments[workflow_awb(cid)]["payment_mode"] == "COD"


def test_stopping_cash_on_delivery_is_not_stop(fake):
    cid, _ = talk(fake, "COD_NOT_READY", "cash on delivery band karo, online payment karunga")
    assert state(cid) == "confirming" and written(fake) == []
    assert say(cid, "STOP") and state(cid) == "opted_out"  # a real STOP still works


def test_band_karo_about_messages_is_still_stop(fake):
    cid, _ = talk(fake, "CUSTOMER_NOT_REACHABLE", "message band karo")
    assert state(cid) == "opted_out"


def test_no_problem_go_ahead_is_a_yes(fake):
    talk(fake, "CUSTOMER_NOT_REACHABLE", "tomorrow evening", "ok no problem, go ahead")
    assert written(fake) == ["reattempt"]


def test_a_complaint_about_the_courier_is_not_abuse(fake):
    cid, _ = talk(fake, "CUSTOMER_NOT_REACHABLE", "delivery boy is useless, I was home all day")
    assert state(cid) != "closed"


def test_insults_still_close_the_chat(fake):
    cid, _ = talk(fake, "CUSTOMER_NOT_REACHABLE", "you idiots")
    assert state(cid) == "closed"


def test_sun_lo_is_not_sunday(fake):
    cid, replies = talk(fake, "CUSTOMER_NOT_REACHABLE", "sun lo bhai, shaam ko aana")
    assert state(cid) == "collecting" and draft(cid) == {"type": "reattempt", "date": None, "slot": "evening"}
    assert replies[0] == [agent.say("ask_day", "hinglish")]  # asks the day, never "we can't come on Sunday"


def test_cancelling_after_booking_goes_to_the_desk(fake):
    cid, replies = talk(fake, "CUSTOMER_NOT_REACHABLE", "tomorrow evening", "yes", "cancel it")
    assert written(fake) == ["reattempt"]
    assert "desk" in replies[-1][0].lower()
    assert next(r["attention_reason"] for r in ops.conversations() if r["conversation_id"] == cid) == "change_requested"


def test_a_second_chat_never_books_the_same_shipment_again(fake):
    awb = fake.add_ndr()
    first = start(fake, awb)["conversation_id"]
    second = start(fake, awb)["conversation_id"]
    for cid in (first, second):
        say(cid, "tomorrow evening")
    say(first, "yes")
    replies = say(second, "yes")
    assert written(fake) == ["reattempt"] and "booked" in replies[0].lower()


def test_a_write_cut_off_by_a_crash_is_finished_by_the_job(sandbox):
    cid = live_chat(sandbox)
    say_live(cid, "tomorrow evening")
    with db.connect() as conn:  # "yes" was saved, then the process died before the TMS call
        conv = conn.execute("SELECT id, awb, pending FROM conversations WHERE id = %s", (cid,)).fetchone()
        workflow._new_action(conn, {"id": conv[0], "awb": conv[1]}, conv[2])
        conn.execute("UPDATE conversations SET state = 'writing' WHERE id = %s", (cid,))
        conn.execute("UPDATE actions SET created_at = now() - interval '10 minutes' WHERE conversation_id = %s", (cid,))
    jobs.run()
    assert written(sandbox) == ["reattempt"] and state(cid) == "resolved"


def test_one_failed_page_does_not_lose_the_newer_failed_deliveries(sandbox, monkeypatch):
    recent = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat().replace("+00:00", "Z")
    awbs = [sandbox.add_ndr(attempted_at=recent) for _ in range(120)]  # pages 1-3 of 50
    real = workflow.TMS.ndr_page

    def flaky(self, page, *a, **k):
        if page == 2 and not flaky.failed:
            flaky.failed = True
            raise workflow.TMSUnavailable("no answer")
        return real(self, page, *a, **k)
    flaky.failed = False
    monkeypatch.setattr(workflow.TMS, "ndr_page", flaky)
    try:
        jobs.run()
    except workflow.TMSUnavailable:
        pass
    jobs.run()
    assert all(len(chat_for(awb)) == 1 for awb in awbs)


def workflow_awb(cid):
    with db.connect() as conn:
        return conn.execute("SELECT awb FROM conversations WHERE id = %s", (cid,)).fetchone()[0]


def draft(cid):
    with db.connect() as conn:
        return conn.execute("SELECT draft FROM conversations WHERE id = %s", (cid,)).fetchone()[0]


def say_live(cid, text):
    return workflow.handle(cid, text)


# Found by trying fresh messages against the new rules, before they shipped.

def test_not_wanting_it_in_hinglish_is_not_keeping_it(fake):
    cid, _ = talk(fake, "CUSTOMER_REFUSED", "nahi chahiye mujhe")
    assert state(cid) == "confirming"  # the return is proposed, and still needs a yes


def test_yes_with_the_same_words_confirms(fake):
    talk(fake, "CUSTOMER_REFUSED", "I never ordered this", "yes please return it")
    assert written(fake) == ["rto"]


def test_please_stop_is_stop(fake):
    cid, _ = talk(fake, "CUSTOMER_NOT_REACHABLE", "please stop")
    assert state(cid) == "opted_out"


def test_an_insult_about_the_courier_is_not_abuse(fake):
    for text in ["the courier is an idiot", "courier wala pagal hai kya", "bloody hell, i was home!"]:
        cid, _ = talk(fake, "CUSTOMER_NOT_REACHABLE", text)
        assert state(cid) != "closed", text


def test_cancelling_one_slot_for_another_in_hindi(fake):
    cid, _ = talk(fake, "CUSTOMER_NOT_REACHABLE", "सुबह वाला रद्द करो, कल शाम को आना", "हाँ")
    assert fake.shipments[workflow_awb(cid)]["next_attempt"]["slot"] == "evening"


def test_repeating_the_booked_slot_is_not_a_change(fake):
    cid, replies = talk(fake, "CUSTOMER_NOT_REACHABLE", "tomorrow evening", "yes", "see you tomorrow evening then")
    assert "desk" not in replies[-1][0].lower()
    assert next(r["attention_reason"] for r in ops.conversations() if r["conversation_id"] == cid) is None


def test_no_online_is_not_paying_online(fake):
    cid, _ = talk(fake, "COD_NOT_READY", "no online, only cash")
    assert state(cid) != "confirming" and written(fake) == []


def test_a_corrected_house_number_keeps_the_correction_words_out_of_the_address(fake):
    talk(fake, "ADDRESS_ISSUE", "Flat 12, 3rd cross, near Metro, 560038", "no, flat 21 not 12", "yes")
    [address] = [w for w in writes(fake) if w.url.path.endswith("/address")]
    assert "not" not in address.content.decode()
