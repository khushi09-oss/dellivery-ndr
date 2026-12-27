"""The model fallback: only for messages the rules can't read, only masked text, and its answer is only a proposal."""
import json

import httpx2
import pytest

from app import agent, llm, ops
from tests.test_eval_api import row, say, state
from tests.test_flows import chat, fake, written  # noqa: F401  (fake is a fixture)


class FakeModel:
    """Stands in for Gemini: records what was sent and answers with a fixed choice."""

    def __init__(self, answer=None, status=200, error=None, usage=(1000, 100)):
        self.answer, self.status, self.error, self.usage, self.sent = answer, status, error, usage, []

    def __call__(self, url, headers, json, timeout):
        self.sent.append(json)
        if self.error:
            raise self.error
        text = json_dumps(self.answer) if isinstance(self.answer, dict) else (self.answer or "")
        return httpx2.Response(self.status, json={
            "candidates": [{"content": {"parts": [{"text": text}]}}],
            "usageMetadata": {"promptTokenCount": self.usage[0], "candidatesTokenCount": self.usage[1]},
        })


json_dumps = json.dumps


@pytest.fixture
def model(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key-not-real")

    def use(**kw):
        m = FakeModel(**kw)
        monkeypatch.setattr(llm, "_post", m)
        return m
    return use


def test_mask_hides_numbers_and_the_customer_name():
    assert llm.mask("Kavya here, call 98765 43210 after the 5th", "Kavya") == "[name] here, call ##### ##### after the #th"
    assert llm.mask("kavya bol rahi hoon", "Kavya") == "[name] bol rahi hoon"
    assert llm.mask("मेरा नंबर ९८७६५ है", None) == "मेरा नंबर ##### है"


def test_only_a_listed_choice_is_accepted(model):
    for bad in [{"choice": "refund_now", "slot": "none"}, {"choice": "reattempt", "slot": "night"}, "not json"]:
        model(answer=bad)
        answer, _ = llm.understand("whenever you like", reason="CUSTOMER_NOT_REACHABLE", asking="a day and slot", name=None)
        assert answer is None


def test_unclear_wording_is_proposed_from_the_model_and_written_only_after_yes(fake, model):
    m = model(answer={"choice": "reattempt", "slot": "afternoon"})
    awb, cid, replies = chat(fake, "CUSTOMER_NOT_REACHABLE", "I'll be home once my office closes", "wednesday")
    assert replies[0] == [agent.say("ask_day", "en")]  # the slot from the model; the day only from the customer
    assert row("SELECT intent FROM messages WHERE conversation_id = %s AND sender = 'customer' ORDER BY id LIMIT 1",
               cid)[0].startswith("AI read: afternoon")
    assert state(cid) == "confirming" and fake.applied == [] and "23 Dec, afternoon" in replies[1][0]  # a proposal, not a write
    say(cid, "yes")
    assert written(fake, "reattempt") == [{"date": "2026-12-23", "slot": "afternoon"}]
    assert len(m.sent) == 1  # "yes" was read by the rules: no second call


def test_what_is_sent_has_no_number_or_name(fake, model):
    m = model(answer={"choice": "unclear", "slot": "none"})
    chat(fake, "CUSTOMER_NOT_REACHABLE", "Kavya speaking, my other number is 9123456780, whenever you like", name="Kavya Sharma")
    sent = json_dumps(m.sent[0])
    assert "9123456780" not in sent and "Kavya" not in sent and "[name]" in sent


def test_model_down_or_slow_gives_the_same_reply_as_without_it(fake, model, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY")
    _, _, without = chat(fake, "CUSTOMER_NOT_REACHABLE", "whenever you like")
    monkeypatch.setenv("LLM_API_KEY", "test-key-not-real")
    for broken in [dict(error=httpx2.ReadTimeout("slow")), dict(status=429), dict(status=500)]:
        model(**broken)
        _, cid, replies = chat(fake, "CUSTOMER_NOT_REACHABLE", "whenever you like")
        assert replies == without and state(cid) == "contacted"


def test_stop_and_addresses_never_reach_the_model(fake, model):
    m = model(answer={"choice": "unclear", "slot": "none"})
    chat(fake, "CUSTOMER_NOT_REACHABLE", "STOP")
    chat(fake, "ADDRESS_ISSUE", "you people never get it right")  # address chats are never sent
    chat(fake, "CUSTOMER_REFUSED", "near the blue gate, opposite the school")  # landmark-like text
    assert m.sent == []


def test_a_return_from_the_model_still_needs_a_yes(fake, model):
    m = model(answer={"choice": "return", "slot": "none"})
    awb, cid, replies = chat(fake, "CUSTOMER_REFUSED", "my brother ordered it by mistake, we have one already")
    assert len(m.sent) == 1 and replies[0] == [agent.say("confirm_rto", "en", brand="Wakefit")] and fake.applied == []


def test_model_cost_counts_in_cost_per_rescue(fake, model):
    model(answer={"choice": "reattempt", "slot": "evening"}, usage=(1000, 100))
    chat(fake, "CUSTOMER_NOT_REACHABLE", "I'll be free once my shift ends", "tomorrow", "yes", brand="CostTestBrand")
    m = ops.metrics(brand="CostTestBrand")
    cost = (1000 * 0.30 + 100 * 2.50) / 1e6 * llm.INR_PER_USD  # paid-tier list price
    assert m["rescued"] == 1 and m["cost_inr_total"] == pytest.approx(cost) and m["cost_per_rescue_inr"] == round(cost, 2)


def test_the_model_never_answers_a_yes_no_question_so_it_can_never_confirm_a_write(fake, model):
    m = model(answer={"choice": "yes", "slot": "none"})
    awb, cid, replies = chat(fake, "CUSTOMER_NOT_REACHABLE", "tomorrow evening", "sounds good to me")
    assert state(cid) == "confirming" and fake.applied == [] and m.sent == []
    model(answer={"choice": "return", "slot": "none"})
    awb, cid, _ = chat(fake, "CUSTOMER_REFUSED", "return it", "hmm whatever you think")  # a return is waiting for yes
    assert state(cid) == "confirming" and fake.applied == []


def test_an_address_being_collected_never_reaches_the_model(fake, model):
    m = model(answer={"choice": "unclear", "slot": "none"})
    chat(fake, "COD_NOT_READY", "Flat 9, Lake View Road, 560038", "whatever is easiest for you")  # an address draft is open
    assert m.sent == []


def test_a_day_from_the_model_is_never_used(fake, model):
    model(answer={"choice": "reattempt", "day": "today", "slot": "evening"})  # a guessed day, even if the model sends one
    awb, cid, replies = chat(fake, "CUSTOMER_NOT_REACHABLE", "I'll be home once my office closes")
    assert replies[0] == [agent.say("ask_day", "en")] and state(cid) == "collecting"
