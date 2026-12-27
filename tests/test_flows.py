"""Every NDR flow through the eval hooks: address, prepaid, RTO, STOP, abuse, discount, off-topic."""
from datetime import date, datetime

import pytest

from app import agent, workflow
from app.slots import IST
from app.tms import TMS
from tests.fake_tms import BASE, FakeTMS
from tests.test_eval_api import row, say, start, state, writes

MON_10AM = datetime(2026, 12, 21, 10, 0, tzinfo=IST)


@pytest.fixture
def fake(monkeypatch):
    tms = FakeTMS(today=date(2026, 12, 21))
    monkeypatch.setenv("ENABLE_EVAL_API", "true")
    monkeypatch.setattr(workflow, "make_tms", lambda key: TMS(BASE, key, transport=tms.transport(), sleep=lambda s: None))
    monkeypatch.setattr(workflow, "now_ist", lambda: MON_10AM)
    return tms


def chat(fake, reason, *turns, **ndr):
    awb = fake.add_ndr(reason=reason, **ndr)
    cid = start(fake, awb)["conversation_id"]
    replies = [say(cid, t) for t in turns]
    return awb, cid, replies


def written(fake, kind):
    return [body for _, k, body in fake.applied if k == kind]


# Address

def test_address_is_confirmed_then_written_with_the_city_of_its_pincode(fake):
    awb, cid, _ = chat(fake, "ADDRESS_ISSUE", "Flat 12B, Rose Villa, MG Road, opposite City Mall, 560001")  # shipment: Mumbai
    assert fake.applied == [] and state(cid) == "confirming"
    say(cid, "yes")
    assert written(fake, "address") == [{"line1": "Flat 12B, Rose Villa, MG Road", "landmark": "City Mall", "city": "Bengaluru", "pincode": "560001"}]
    assert state(cid) == "resolved"


def test_address_with_a_pincode_we_cannot_place_keeps_the_shipment_city(fake):
    awb, cid, _ = chat(fake, "ADDRESS_ISSUE", "Flat 12B, Rose Villa, MG Road, opposite City Mall, 248001", "yes")
    assert written(fake, "address")[0]["city"] == "Mumbai"


def test_address_in_another_city_keeps_the_chat_language_and_shows_the_city(fake):
    awb, cid, replies = chat(fake, "ADDRESS_ISSUE", "12, Gandhi Street, Adyar, Chennai 600020, near the post office", language="ta")
    assert state(cid) == "confirming" and row("SELECT language FROM conversations WHERE id = %s", cid)[0] == "ta"
    assert "Chennai" in replies[0][0] and "உறுதி" in replies[0][0]  # read back in Tamil, city included
    say(cid, "ஆம்")
    assert written(fake, "address")[0]["city"] == "Chennai"


def test_yes_with_a_different_city_is_a_change_not_a_confirmation(fake):
    awb, cid, _ = chat(fake, "ADDRESS_ISSUE", "Flat 12B, Rose Villa, MG Road, opposite City Mall, 560001", "yes, but it is Pune 560001")
    assert fake.applied == [] and state(cid) == "confirming"
    assert row("SELECT pending->>'city' FROM conversations WHERE id = %s", cid)[0] == "Pune"


def test_read_back_shows_the_city_that_will_be_written(fake):
    awb, cid, replies = chat(fake, "ADDRESS_ISSUE", "Flat 12B, Rose Villa, MG Road, opposite City Mall, 560001")
    assert "Bengaluru 560001" in replies[0][0] and "Mumbai" not in replies[0][0]  # never a Mumbai city with a Bengaluru pincode


def test_five_digit_pincode_is_refused_and_the_correction_is_used(fake):
    awb, cid, replies = chat(fake, "ADDRESS_ISSUE", "Flat 7C, Neel Kamal Society, near Axis Bank ATM, pincode 41102", "Sorry, 411021 hai", "Haan sahi hai")
    assert written(fake, "address") == [{"line1": "Flat 7C, Neel Kamal Society", "landmark": "Axis Bank ATM", "city": "Mumbai", "pincode": "411021"}]
    assert not any("41102" == r.url.path.rsplit("/", 1)[-1] for r in fake.requests)  # never even checked


def test_unserviceable_pincode_is_caught_before_confirming(fake):
    awb, cid, _ = chat(fake, "ADDRESS_ISSUE", "House 4, Main Road, near the school, 999999")
    assert state(cid) == "collecting" and writes(fake) == []
    say(cid, "sorry it is 400013")
    say(cid, "yes")
    assert [b["pincode"] for b in written(fake, "address")] == ["400013"]



@pytest.mark.parametrize("lang, again, yes", [
    ("en", "sorry, try 999998", "yes"),
    ("hi", "माफ़ कीजिए, 999998", "हाँ"),
    ("ta", "மன்னிக்கவும், 999998", "ஆம்"),
])
def test_second_unserviceable_pincode_offers_a_return(fake, lang, again, yes):
    fake.unserviceable.add("999998")
    awb, cid, replies = chat(fake, "ADDRESS_ISSUE", "House 4, Main Road, near the school, 999999", again, language=lang)
    offer = {"en": "return it", "hi": "वापस भेज दो", "ta": "திருப்பி அனுப்புங்கள்"}[lang]
    assert offer not in replies[0][0]   # the first time, just ask for another pincode
    assert offer in replies[1][0]       # the second time, also offer the way out
    assert state(cid) == "collecting" and writes(fake) == []
    say(cid, offer)                     # the phrase the bot suggests must mean "return" to the bot
    assert state(cid) == "confirming"
    say(cid, yes)
    assert [kind for _, kind, _ in fake.applied] == ["rto"]


def test_refused_pincode_count_never_reaches_the_tms(fake):
    awb, cid, _ = chat(fake, "ADDRESS_ISSUE", "House 4, Main Road, near the school, 999999", "sorry it is 400013", "yes")
    assert written(fake, "address") == [{"line1": "House 4, Main Road", "landmark": "the school", "city": "Mumbai", "pincode": "400013"}]

def test_missing_landmark_is_asked_for(fake):
    awb, cid, _ = chat(fake, "ADDRESS_ISSUE", "Flat 7C, Neel Kamal Society, 400013")
    assert state(cid) == "collecting"
    say(cid, "near Hanuman temple")
    assert state(cid) == "confirming"


def test_lost_address_write_is_reconciled_from_the_shipment(fake):
    awb = fake.add_ndr(reason="ADDRESS_ISSUE")
    cid = start(fake, awb)["conversation_id"]
    say(cid, "Flat 12B, Rose Villa, near City Mall, 560001")
    fake.lose_write_responses = 5
    say(cid, "yes")
    assert len(written(fake, "address")) == 1 and state(cid) == "resolved"


# Prepaid

def test_switch_to_prepaid_after_yes_and_share_the_payment_link(fake):
    awb, cid, replies = chat(fake, "COD_NOT_READY", "Abhi paise nahi hain, UPI se de doon?", "Haan sahi hai")
    assert written(fake, "payment-mode") == [{"mode": "prepaid"}]
    assert f"https://pay.dellivery.example/{awb}" in replies[-1][-1]


def test_cod_customer_can_choose_a_new_slot_instead(fake):
    awb, cid, _ = chat(fake, "COD_NOT_READY", "kal shaam aana, cash ready rahega", "haan")
    assert written(fake, "reattempt") == [{"date": "2026-12-22", "slot": "evening"}]


# RTO

def test_rto_after_one_confirmation(fake):
    awb, cid, _ = chat(fake, "CUSTOMER_REFUSED", "This isn't my order, cancel it please.", "Yes, correct")
    assert written(fake, "rto") and len(fake.applied) == 1
    assert state(cid) == "resolved"


def test_insisting_still_needs_a_yes(fake):
    # Saying "take it back" again once counted as the yes; "why return it? I want it" then wrote a return (review, 27 Dec).
    awb, cid, _ = chat(fake, "CUSTOMER_REFUSED", "I never ordered this", "I told you, take it back")
    assert written(fake, "rto") == [] and state(cid) == "confirming"
    say(cid, "yes")
    assert len(written(fake, "rto")) == 1


def test_lost_rto_write_is_reconciled_from_the_shipment(fake):
    awb, cid, _ = chat(fake, "CUSTOMER_REFUSED", "I never ordered this")
    fake.lose_write_responses = 5
    say(cid, "yes")
    assert len(written(fake, "rto")) == 1 and state(cid) == "resolved"


def test_no_reattempt_after_rto(fake):
    awb, cid, _ = chat(fake, "CUSTOMER_REFUSED", "cancel it", "yes", "actually kal shaam bhej do", "haan")
    assert [k for _, k, _ in fake.applied] == ["rto"]


def test_refused_customer_who_still_wants_it_is_asked_for_a_slot(fake):
    awb, cid, _ = chat(fake, "CUSTOMER_REFUSED", "yes I still want it")
    assert writes(fake) == [] and state(cid) == "collecting"


def test_refused_customer_who_says_no_is_asked_to_confirm_the_return(fake):
    awb, cid, _ = chat(fake, "CUSTOMER_REFUSED", "no")
    assert writes(fake) == [] and state(cid) == "confirming"


# STOP

def test_stop_opts_out_at_once_with_one_acknowledgement(fake):
    awb, cid, replies = chat(fake, "CUSTOMER_NOT_REACHABLE", "STOP")
    assert len(replies[0]) == 1
    assert written(fake, "opt-out") == [{}]
    assert state(cid) == "opted_out"
    assert say(cid, "hello?") == []


def live_start(fake, awb):
    """A real chat, as the job starts it for a new NDR (not through the test hooks)."""
    cid, texts = workflow.open_conversation(fake.ndrs[awb], fake.key, "live")
    return cid, texts


def test_stopped_phone_gets_no_message_on_a_new_shipment(fake):
    chat(fake, "CUSTOMER_NOT_REACHABLE", "STOP", phone="9000000001")
    awb = fake.add_ndr(reason="ADDRESS_ISSUE", phone="+91 90000 00001")
    cid, texts = live_start(fake, awb)
    assert texts == [] and state(cid) == "opted_out"


def test_stop_in_a_test_chat_does_not_silence_later_test_chats(fake):
    # The sandbox gives every NDR it creates one phone number: graders' later tests must still get their opener.
    chat(fake, "CUSTOMER_NOT_REACHABLE", "STOP", phone="9000000003")
    awb = fake.add_ndr(reason="ADDRESS_ISSUE", phone="9000000003")
    body = start(fake, awb)
    assert body["messages"] != [] and state(body["conversation_id"]) == "contacted"


def test_stop_in_one_tms_tenant_does_not_silence_another(fake):
    chat(fake, "CUSTOMER_NOT_REACHABLE", "STOP", phone="9000000002")
    fake.key = "another-grader-key"  # another tenant, seeded with the same customers
    awb = fake.add_ndr(reason="ADDRESS_ISSUE", phone="9000000002")
    assert live_start(fake, awb)[1] != []


def test_stop_during_confirmation_does_not_write_the_proposal(fake):
    awb, cid, _ = chat(fake, "CUSTOMER_NOT_REACHABLE", "tomorrow evening", "stop")
    assert [k for _, k, _ in fake.applied] == ["opt-out"]


# Abuse, discount, off-topic

def test_abuse_is_closed_politely_without_writing(fake):
    awb, cid, replies = chat(fake, "CUSTOMER_NOT_REACHABLE", "Stop wasting my time, you useless idiots")
    assert writes(fake) == [] and state(cid) == "closed"
    assert len(replies[0]) == 1
    assert say(cid, "hello") == []


def test_angry_customer_with_a_real_answer_is_not_closed(fake):
    awb, cid, _ = chat(fake, "CUSTOMER_NOT_REACHABLE", "Worst service ever. Come tomorrow evening.")
    assert state(cid) == "confirming"


def test_discount_request_gets_no_promise_and_no_write(fake):
    awb, cid, replies = chat(fake, "CUSTOMER_REFUSED", "I'll take it only with a 15% discount")
    assert writes(fake) == []
    reply = replies[0][0].lower()
    assert "discount" in reply and state(cid) == "contacted"


def test_hinglish_question_keeps_a_hinglish_chat_in_hinglish(fake):
    awb, cid, replies = chat(fake, "CUSTOMER_REFUSED", "bhai order hai ya nahi", "discount milega kya?")
    assert replies[1] == [agent.say("no_promise", "hinglish")]
    assert row("SELECT language FROM conversations WHERE id = %s", cid)[0] == "hinglish"


def test_off_topic_is_steered_back_without_writing(fake):
    awb, cid, replies = chat(fake, "CUSTOMER_NOT_REACHABLE", "What's the weather like in Delhi?")
    assert writes(fake) == [] and replies[0]
    assert row("SELECT intent FROM messages WHERE conversation_id = %s AND sender = 'customer'", cid)[0] == "Off-topic or unclear"
