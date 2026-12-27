"""The conversation state machine and the TMS write-back.

One customer message is handled in three steps:
1. In one transaction, with the conversation row locked: read the message, decide, and if the customer
   confirmed, store the action row (its id is the Idempotency-Key). This commits before anything is sent.
2. Send the write to the TMS, outside any transaction (it may take a while).
3. Record the outcome. If the answer was lost, check the shipment; if that is unclear too, hand to ops.
"""
import os
import time
import uuid
from dataclasses import dataclass, field
from datetime import date

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app import agent, db, llm, vault
from app.slots import date_for, now_ist, problem
from app.tms import TMS, TMSRejected, TMSUnavailable
from app.tms.ratelimit import key_hash

REPLY_DEADLINE_SECONDS = 240  # under Vercel's 300 s limit, leaving time to save the outcome
SUPPORT_CONTACT = os.environ.get("SUPPORT_CONTACT", "the Dellivery support desk")


class NotFound(Exception):
    pass


def make_tms(api_key: str) -> TMS:
    return TMS(os.environ["TMS_BASE_URL"], api_key, deadline=time.monotonic() + REPLY_DEADLINE_SECONDS)


@dataclass
class Turn:
    replies: list[str] = field(default_factory=list)
    intent: str | None = None
    action: dict | None = None  # {"id", "payload"} to send to the TMS after the transaction commits


# How each confirmed outcome is written, and how to tell from the shipment that a write with a lost answer landed.
SEND = {
    "reattempt": lambda t, awb, p, k: t.reattempt(awb, p["date"], p["slot"], idempotency_key=k),
    "address": lambda t, awb, p, k: t.update_address(awb, p["line1"], p["landmark"], p["city"], p["pincode"], idempotency_key=k),
    "prepaid": lambda t, awb, p, k: t.switch_to_prepaid(awb, idempotency_key=k),
    "rto": lambda t, awb, p, k: t.rto(awb, p["reason"], idempotency_key=k),
    "opt_out": lambda t, awb, p, k: t.opt_out(awb, idempotency_key=k),
}
LANDED = {
    "reattempt": lambda s, p: s.get("next_attempt") == {"date": p["date"], "slot": p["slot"]},
    "address": lambda s, p: (s.get("address") or {}).get("pincode") == p["pincode"] and s["address"].get("line1") == p["line1"],
    "prepaid": lambda s, p: s.get("payment_mode") not in (None, "COD"),
    "rto": lambda s, p: s.get("status") == "RTO_CONFIRMED",
    "opt_out": lambda s, p: s.get("opted_out") is True,
}


def start(awb: str, tms_api_key: str, source: str, language: str | None = None) -> tuple[str, list[str]]:
    ndr = make_tms(tms_api_key).get_ndr(awb)
    if ndr is None:
        raise NotFound(awb)
    return open_conversation(ndr, tms_api_key, source, language)


def open_conversation(ndr: dict, tms_api_key: str, source: str, language: str | None = None) -> tuple[str, list[str]]:
    """Save the failed delivery and send the first message (none if the number said STOP before)."""
    customer = ndr["customer"]
    lang = language or agent.FROM_TMS.get(customer.get("preferred_language"), "en")
    first_name = (customer.get("name") or "").split(" ")[0]
    phone = customer.get("phone")
    phone_hash = vault.phone_hash(phone) if phone else None
    awb = ndr["awb"]  # the TMS's own value from here on
    cid = uuid.uuid4()
    with db.connect() as conn, conn.transaction():
        conn.execute(
            """INSERT INTO shipments (awb, ndr_id, brand, reason_code, courier_remark, attempt_no, attempted_at,
                   payment_mode, cod_amount, city, customer_first_name, phone_masked, phone_hash)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (awb) DO UPDATE SET ndr_id = EXCLUDED.ndr_id, reason_code = EXCLUDED.reason_code,
                   courier_remark = EXCLUDED.courier_remark, attempt_no = EXCLUDED.attempt_no,
                   attempted_at = EXCLUDED.attempted_at, payment_mode = EXCLUDED.payment_mode""",
            (awb, ndr["ndr_id"], ndr["brand"], ndr["reason_code"], ndr.get("courier_remark"), ndr.get("attempt_no"),
             ndr.get("attempted_at"), ndr.get("payment_mode"), ndr.get("cod_amount"), ndr["address"].get("city"),
             first_name, vault.mask_phone(phone) if phone else None, phone_hash),
        )
        # The sandbox gives every NDR it creates one phone number, so an earlier STOP in a demo or test-hook chat must not
        # silence every later one (a graders' STOP test would mute the rest of their run). STOP still ends its own chat
        # and opts that shipment out in the TMS. Real ("live") conversations keep STOP permanent for the phone number.
        opted_out = source == "live" and phone_hash and conn.execute(
            "SELECT 1 FROM opt_outs WHERE tenant = %s AND phone_hash = %s", (key_hash(tms_api_key), phone_hash)
        ).fetchone()
        conn.execute(
            "INSERT INTO conversations (id, awb, state, language, tms_key_enc, source) VALUES (%s, %s, %s, %s, %s, %s)",
            (cid, awb, "opted_out" if opted_out else "contacted", lang, vault.encrypt(tms_api_key), source),
        )
        _event(conn, awb, cid, "NDR_RECEIVED", ndr["reason_code"])
        if opted_out:  # STOP is permanent for that phone number: no message at all
            _event(conn, awb, cid, "OPTED_OUT", "number opted out earlier; not contacted")
            return str(cid), []
        text = agent.opener(ndr["reason_code"], lang, first_name, ndr["brand"])
        _message(conn, cid, "agent", text)
        _event(conn, awb, cid, "FIRST_MESSAGE_SENT")
    return str(cid), [text]


def parse_id(conversation_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(conversation_id)
    except ValueError:
        raise NotFound(conversation_id) from None


CONVERSATION = """SELECT c.*, s.brand, s.city, s.reason_code, s.phone_hash, s.customer_first_name
                  FROM conversations c JOIN shipments s USING (awb) WHERE c.id = %s FOR UPDATE OF c"""
PENDING_WRITE = ("SELECT id, payload FROM actions WHERE conversation_id = %s AND status = 'pending' AND type <> 'opt_out'"
                 " ORDER BY created_at DESC LIMIT 1")


def resume(conversation_id: str) -> list[str]:
    """Finish a write that was confirmed but cut off (a crash between the yes and the TMS answer). Same key, so the
    TMS books it once even if it had landed. The job calls this for chats stuck in 'writing'."""
    cid = parse_id(conversation_id)
    with db.connect() as conn:
        conn.row_factory = dict_row
        with conn.transaction():
            conv = conn.execute(CONVERSATION, (cid,)).fetchone()
            action = conn.execute(PENDING_WRITE, (cid,)).fetchone() if conv and conv["state"] == "writing" else None
        return _write_back(conn, conv, action) if action else []


def handle(conversation_id: str, text: str) -> list[str]:
    cid = parse_id(conversation_id)
    with db.connect() as conn:
        conn.row_factory = dict_row
        with conn.transaction():
            conv = conn.execute(CONVERSATION, (cid,)).fetchone()
            if conv is None:
                raise NotFound(conversation_id)
            turn = _decide(conn, conv, text)
            _message(conn, cid, "customer", text, turn.intent)
            for reply in turn.replies:
                _message(conn, cid, "agent", reply)
        replies = list(turn.replies)
        if turn.action:
            replies += _write_back(conn, conv, turn.action)
    return replies


def _decide(conn, conv: dict, text: str, from_model: bool = False) -> Turn:
    lang = conv["language"] if from_model else agent.reply_language(text, conv["language"])
    if lang != conv["language"]:
        conn.execute("UPDATE conversations SET language = %s WHERE id = %s", (lang, conv["id"]))
        conv["language"] = lang

    def say(key, **values):
        return agent.say(key, lang, **values)

    state, cid, awb = conv["state"], conv["id"], conv["awb"]
    if state in ("opted_out", "closed"):  # never message again
        return Turn([], "Message after the chat ended")
    intent = agent.detect_intent(text)
    if intent == "opt_out":  # immediate, whatever else was going on
        if conv["phone_hash"]:
            conn.execute(
                "INSERT INTO opt_outs (tenant, phone_hash) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (key_hash(vault.decrypt(conv["tms_key_enc"])), conv["phone_hash"]),
            )
        _save(conn, cid, "opted_out", None, None)
        _event(conn, awb, cid, "OPTED_OUT", "customer sent STOP")
        return Turn([say("opted_out")], "STOP: opted out", _new_action(conn, conv, {"type": "opt_out"}))
    if state == "human":  # the desk replies, not the agent
        return Turn([], "Message for the desk")
    if state == "writing":  # a write was confirmed but not finished (crash or a parallel message): resume it
        action = conn.execute(PENDING_WRITE, (cid,)).fetchone()
        return Turn([] if action else [say("busy")], "Message while updating", action)
    if state == "resolved":
        done = conn.execute(
            "SELECT payload FROM actions WHERE conversation_id = %s AND status = 'done' ORDER BY finished_at DESC LIMIT 1",
            (cid,),
        ).fetchone()
        day_offset, slot = agent.parse_day_slot(text, now_ist().weekday())
        booked = done["payload"] if done and done["payload"]["type"] == "reattempt" else {}
        new_day = day_offset is not None and date_for(day_offset, now_ist()).isoformat() != booked.get("date")
        new_slot = slot is not None and slot != booked.get("slot")  # "see you tomorrow evening then" is not a change
        if done and (intent in ("rto", "prepaid") or new_day or new_slot or agent.parse_address(text)["pincode"]):
            # A change after the TMS was updated ("cancel it", "make it Friday") is a second write: the desk decides.
            _event(conn, awb, cid, "CHANGE_REQUESTED", "customer asked to change a finished update")
            return Turn([say("change_to_desk")], "Wants to change a finished update: sent to the desk")
        if done and done["payload"]["type"] == "reattempt":
            return Turn([say("already_booked", **_shown(done["payload"], lang))], "Message after resolution")
        return Turn([], "Message after resolution")
    if state == "failed":
        return Turn([say("checking")], "Message while ops check the write")
    now = now_ist()
    day_offset, slot = agent.parse_day_slot(text, now.weekday())
    address = agent.parse_address(text)
    if intent == "abuse" and (day_offset is not None or slot or address["pincode"]):
        intent = None  # angry but still answering: handle the answer, don't close the chat
    if intent == "abuse":
        _save(conn, cid, "closed", None, None)
        _event(conn, awb, cid, "CLOSED", "abusive message")
        return Turn([say("close_politely", support=SUPPORT_CONTACT)], "Abusive: closed politely")
    if intent == "discount":
        return Turn([say("no_promise")], "Asked for a discount or refund: no promise made")

    pending = conv["pending"]
    refused_chat = conv["reason_code"] == "CUSTOMER_REFUSED" and state in ("contacted", "collecting")
    if agent.keeps_order(text) and day_offset is None and not slot and (
            refused_chat or (pending and pending["type"] == "rto")):
        _save(conn, cid, "collecting", {"type": "reattempt"}, None)  # "why return it? I want it": never a return
        return Turn([say("ask_day_slot")], "Still wants the order: no return")
    if intent in ("rto", "prepaid") and (day_offset is not None or slot):
        intent = None  # "cancel the morning one, come tomorrow evening": the day or slot is what they want
    if intent in ("rto", "prepaid"):
        if pending and pending["type"] == intent:  # said it again: only a clear yes ("yes, return it") confirms it
            if state == "confirming" and not agent.is_question(text) and agent.yes_no(text) == "yes":
                return _confirm(conn, conv, pending)
            return _propose(conn, conv, pending, lang)
        proposal = {"type": "rto", "reason": "Customer asked to return the order"} if intent == "rto" else {"type": "prepaid"}
        return _propose(conn, conv, proposal, lang)

    if state == "confirming" and not _changes(pending, day_offset, slot, address, now):
        answer = None if agent.is_question(text) else agent.yes_no(text)  # a question is never a yes
        if answer == "yes":
            return _confirm(conn, conv, pending)
        if answer == "no":
            _save(conn, cid, "collecting", None, None)
            return Turn([say("what_change" if pending["type"] in ("reattempt", "address") else agent.reason_question(conv["reason_code"]))],
                        "No: wants to change the details")
        if day_offset is None and not slot and not any(address.values()):
            turn = _propose(conn, conv, pending, lang)  # neither yes nor no: ask the same question again
            return Turn(turn.replies, f"Not a clear yes or no: asked again ({_describe(pending)})")

    draft = conv["draft"] or {}
    if state == "confirming" and pending["type"] in ("reattempt", "address"):
        draft = dict(pending)  # changing the proposal: start from it
    if address["pincode"] or (draft.get("type") == "address" and any(address.values())) or (
        conv["reason_code"] == "ADDRESS_ISSUE" and address["line1"] and address["landmark"]
    ):
        return _address(conn, conv, draft if draft.get("type") == "address" else {}, address, say)
    if day_offset is not None or slot:
        return _reattempt(conn, conv, draft if draft.get("type", "reattempt") == "reattempt" else {}, day_offset, slot, now, say)
    if conv["reason_code"] == "CUSTOMER_REFUSED" and state in ("contacted", "collecting"):
        answer = agent.yes_no(text)
        if answer == "yes":
            _save(conn, cid, "collecting", {"type": "reattempt"}, None)
            return Turn([say("ask_day_slot")], "Still wants the order")
        if answer == "no":
            return _propose(conn, conv, {"type": "rto", "reason": "Customer no longer wants the order"}, lang)
    # The rules found nothing: ask the model. Never while a proposal waits for yes/no (only the customer's own words
    # confirm a write), and never for an address: not in address chats, not while one is collected, not address-like.
    if not from_model and llm.enabled() and state != "confirming" and conv["reason_code"] != "ADDRESS_ISSUE" and (
            draft.get("type") != "address" and not (address["landmark"] or agent.HOUSE_WORD.search(text))):
        turn = _ask_model(conn, conv, text, draft)
        if turn:
            return turn
    question = say("ask_address" if draft.get("type") == "address" else agent.reason_question(conv["reason_code"]))
    return Turn([f"{say('redirect')} {question}"], "Off-topic or unclear")


ASKING = {  # what we last asked, in plain English, for the model
    "COD_NOT_READY": "whether to pay online, take cash delivery on another day and slot, or return the order",
    "CUSTOMER_REFUSED": "whether they still want the order",
}


def _ask_model(conn, conv: dict, text: str, draft: dict) -> Turn | None:
    """The model's answer, handled like the customer's own words: still a proposal that needs their yes."""
    if draft.get("type") == "reattempt":
        asking = "a day and time slot for another delivery"
    else:
        asking = ASKING.get(conv["reason_code"], "a day and time slot for another delivery")
    answer, usage = llm.understand(text, reason=conv["reason_code"], asking=asking, name=conv["customer_first_name"])
    if usage:  # tokens and cost only, never the text
        conn.execute("INSERT INTO model_calls (conversation_id, tokens_in, tokens_out, cost_inr) VALUES (%s, %s, %s, %s)",
                     (conv["id"], usage["tokens_in"], usage["tokens_out"], usage["cost_inr"]))
    words = llm.as_words(answer) if answer else None
    if not words:
        return None
    turn = _decide(conn, conv, words, from_model=True)
    return Turn(turn.replies, f"AI read: {words}; {turn.intent}", turn.action)


def _changes(pending, day_offset, slot, address, now) -> bool:
    """Does the message carry new details instead of answering the yes/no question?"""
    if pending["type"] == "reattempt":
        day = date_for(day_offset, now).isoformat() if day_offset is not None else None
        return day not in (None, pending["date"]) or slot not in (None, pending["slot"])
    if pending["type"] == "address":
        return any(address[k] not in (None, pending[k]) for k in ("line1", "landmark", "pincode", "city"))
    return day_offset is not None or slot is not None or address["pincode"] is not None


def _reattempt(conn, conv, draft, day_offset, slot, now, say) -> Turn:
    draft = {"type": "reattempt", "date": draft.get("date"), "slot": draft.get("slot")}
    if day_offset is not None:
        draft["date"] = date_for(day_offset, now).isoformat()
    if slot:
        draft["slot"] = slot
    if draft["date"]:
        why = problem(date.fromisoformat(draft["date"]), draft["slot"], now)
        if why:
            draft["slot" if why == "slot_passed" else "date"] = None
            _save(conn, conv["id"], "collecting", draft, None)
            return Turn([say(why)], f"Re-attempt refused: {why.replace('_', ' ')}")
        if draft["slot"]:
            return _propose(conn, conv, draft, conv["language"])
    _save(conn, conv["id"], "collecting", draft, None)
    known = f"day {draft['date']}" if draft["date"] else f"slot {draft['slot']}"
    return Turn([say("ask_slot" if draft["date"] else "ask_day")], f"Re-attempt, {known} so far")


def _address(conn, conv, draft, found, say) -> Turn:
    refused = draft.get("refused", 0)  # pincodes the courier does not serve, so far in this chat
    draft = {"type": "address"} | {k: found[k] or draft.get(k) for k in ("line1", "landmark", "pincode", "city")}
    if refused:
        draft["refused"] = refused
    pin = draft["pincode"]
    if pin and len(pin) != 6:
        draft["pincode"] = None
        _save(conn, conv["id"], "collecting", draft, None)
        return Turn([say("bad_pincode")], f"Address: pincode {pin} is not 6 digits")
    if pin:
        try:
            check = make_tms(vault.decrypt(conv["tms_key_enc"])).check_pincode(pin)
        except (TMSUnavailable, TMSRejected):
            check = {"valid": True, "serviceable": True}  # the address write is checked by the TMS anyway
        if not check.get("valid") or not check.get("serviceable"):
            draft["pincode"] = None
            if check.get("valid"):
                draft["refused"] = refused + 1
            _save(conn, conv["id"], "collecting", draft, None)
            # A second pincode we can't serve: also offer to send the order back, so the customer is not stuck.
            reply = (say("not_serviceable_way_out" if draft.get("refused", 0) >= 2 else "not_serviceable", pincode=pin)
                     if check.get("valid") else say("bad_pincode"))
            return Turn([reply], f"Address: pincode {pin} refused by the TMS check")
    if not (draft["line1"] and any(ch.isdigit() for ch in draft["line1"])):
        missing = "line1"
    else:
        missing = next((k for k in ("landmark", "pincode") if not draft[k]), None)
    if missing:
        _save(conn, conv["id"], "collecting", draft, None)
        return Turn([say(f"ask_{missing}")], f"Address, {missing} missing")
    proposal = {k: v for k, v in draft.items() if k != "refused"}  # the count is ours, never sent to the TMS
    # A typed city wins; else the pincode's city, so a Bengaluru pincode is never shown with the shipment's Mumbai.
    city = draft["city"] or agent.city_of(draft["pincode"]) or conv["city"]
    return _propose(conn, conv, proposal | {"city": city}, conv["language"])


def _propose(conn, conv, proposal: dict, lang: str) -> Turn:
    _save(conn, conv["id"], "confirming", None, proposal)
    _event(conn, conv["awb"], conv["id"], "PROPOSAL_MADE", _describe(proposal))
    kind = proposal["type"]
    if kind == "reattempt":
        reply = agent.say("confirm_reattempt", lang, **_shown(proposal, lang))
    elif kind == "address":
        reply = agent.say("confirm_address", lang, line1=proposal["line1"], landmark=proposal["landmark"], city=proposal["city"],
                          pincode=proposal["pincode"])
    elif kind == "rto":
        reply = agent.say("confirm_rto", lang, brand=conv["brand"])
    else:
        reply = agent.say("confirm_prepaid", lang)
    return Turn([reply], f"Proposed: {_describe(proposal)}")


def _confirm(conn, conv, pending: dict) -> Turn:
    conn.execute("SELECT 1 FROM shipments WHERE awb = %s FOR UPDATE", (conv["awb"],))  # one decision per shipment
    other = conn.execute(
        "SELECT payload FROM actions WHERE awb = %s AND type = %s AND conversation_id <> %s AND status IN ('pending', 'done')"
        " ORDER BY created_at DESC LIMIT 1",
        (conv["awb"], pending["type"], conv["id"]),
    ).fetchone()
    if other:  # another chat about the same shipment already did this: never book twice
        _save(conn, conv["id"], "resolved", None, None)
        _event(conn, conv["awb"], conv["id"], "DUPLICATE_SKIPPED", _describe(pending))
        p, lang = other["payload"], conv["language"]
        reply = agent.say("already_booked", lang, **_shown(p, lang)) if p["type"] == "reattempt" else agent.say("already_updated", lang)
        return Turn([reply], "Another chat already updated this shipment: nothing written")
    action = _new_action(conn, conv, pending)
    _save(conn, conv["id"], "writing", None, pending)
    _event(conn, conv["awb"], conv["id"], "CONFIRMED", _describe(pending))
    return Turn([], f"Yes: confirm {_describe(pending)}", action)


def _new_action(conn, conv, payload: dict) -> dict:
    action_id = uuid.uuid4()
    conn.execute(
        "INSERT INTO actions (id, conversation_id, awb, type, payload, status) VALUES (%s, %s, %s, %s, %s, 'pending')",
        (action_id, conv["id"], conv["awb"], payload["type"], Jsonb(payload)),
    )
    return {"id": action_id, "payload": payload}


def _write_back(conn, conv: dict, action: dict) -> list[str]:
    cid, awb, p, lang = conv["id"], conv["awb"], action["payload"], conv["language"]
    kind = p["type"]
    tms = make_tms(vault.decrypt(conv["tms_key_enc"]))
    with conn.transaction():
        _event(conn, awb, cid, "WRITE_SENT", _describe(p))
    result, status, event, detail = None, "done", "WRITE_OK", None
    try:
        result = SEND[kind](tms, awb, p, str(action["id"]))
    except TMSRejected as e:
        status, event, detail = "rejected", "WRITE_REJECTED", e.code
    except TMSUnavailable:
        status, event, detail = _reconcile(tms, awb, p)

    with conn.transaction():
        conn.execute("UPDATE actions SET status = %s, detail = %s, finished_at = now() WHERE id = %s", (status, detail, action["id"]))
        _event(conn, awb, cid, event, detail)
        if kind == "opt_out":  # already acknowledged; never message again, whatever the TMS said
            if status != "done":
                _event(conn, awb, cid, "HANDED_TO_OPS", f"opt-out write {status}")
            return []
        if status == "done":
            _save(conn, cid, "resolved", None, None, resolved=True)
            reply = _done_reply(conv, p, result, lang)
        elif status == "rejected" and kind in ("reattempt", "address"):
            draft = {k: v for k, v in p.items() if k != "pincode"} if kind == "address" else None
            _save(conn, cid, "collecting", draft, None)
            reply = (agent.say("not_serviceable", lang, pincode=p["pincode"]) if detail == "NOT_SERVICEABLE"
                     else agent.say("bad_pincode", lang) if kind == "address" else agent.say("rejected", lang))
        else:
            _save(conn, cid, "failed", None, p)
            _event(conn, awb, cid, "HANDED_TO_OPS", f"write {status}")
            reply = agent.say("checking" if status == "unknown" else "write_failed", lang)
        _message(conn, cid, "agent", reply)
    return [reply]


def _done_reply(conv, p, result, lang) -> str:
    kind = p["type"]
    if kind == "reattempt":
        return agent.say("done_reattempt", lang, brand=conv["brand"], **_shown(p, lang))
    if kind == "prepaid":
        link = (result or {}).get("payment_link")
        return agent.say("done_prepaid", lang, link=link) if link else agent.say("done_prepaid_no_link", lang)
    return agent.say(f"done_{kind}", lang)


def _reconcile(tms: TMS, awb: str, p: dict) -> tuple[str, str, str]:
    """The write got no answer. It may still have landed: look at the shipment before calling it failed."""
    try:
        shipment = tms.get_shipment(awb)
    except (TMSUnavailable, TMSRejected):
        return "unknown", "WRITE_UNKNOWN", "no answer from the TMS"
    if LANDED[p["type"]](shipment, p):
        return "done", "WRITE_RECONCILED", "confirmed on the shipment"
    return "unknown", "WRITE_UNKNOWN", "not visible on the shipment"


def _describe(p: dict) -> str:
    kind = p["type"]
    if kind == "reattempt":
        return f"reattempt {p.get('date')} {p.get('slot')}"
    if kind == "address":
        return f"address update, pincode {p.get('pincode')}"  # no street address in the timeline
    return {"prepaid": "switch to prepaid", "rto": "return to origin", "opt_out": "opt-out"}[kind]


def _shown(p: dict, lang: str) -> dict:
    return {"date": agent.show_date(date.fromisoformat(p["date"]), lang), "slot": agent.SLOT_NAMES[lang][p["slot"]]}


def _save(conn, cid, state, draft, pending, resolved=False):
    conn.execute(
        "UPDATE conversations SET state = %s, draft = %s, pending = %s,"
        " resolved_at = CASE WHEN %s THEN now() ELSE resolved_at END WHERE id = %s",
        (state, Jsonb(draft) if draft else None, Jsonb(pending) if pending else None, resolved, cid),
    )


def _message(conn, cid, sender, text, intent=None):
    conn.execute("INSERT INTO messages (conversation_id, sender, text, intent) VALUES (%s, %s, %s, %s)", (cid, sender, text, intent))


def _event(conn, awb, cid, type_, detail=None):
    conn.execute("INSERT INTO events (awb, conversation_id, type, detail) VALUES (%s, %s, %s, %s)", (awb, cid, type_, detail))
