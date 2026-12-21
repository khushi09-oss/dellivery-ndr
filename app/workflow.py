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

from app import agent, db, vault
from app.slots import date_for, now_ist, problem
from app.tms import TMS, TMSRejected, TMSUnavailable

REPLY_DEADLINE_SECONDS = 240  # under Vercel's 300 s limit, leaving time to save the outcome


class NotFound(Exception):
    pass


def make_tms(api_key: str) -> TMS:
    return TMS(os.environ["TMS_BASE_URL"], api_key, deadline=time.monotonic() + REPLY_DEADLINE_SECONDS)


@dataclass
class Turn:
    replies: list[str] = field(default_factory=list)
    intent: str | None = None
    action: dict | None = None  # {"id", "payload"} to send to the TMS after the transaction commits


def start(awb: str, tms_api_key: str) -> tuple[str, list[str]]:
    ndr = make_tms(tms_api_key).get_ndr(awb)
    if ndr is None:
        raise NotFound(awb)
    customer = ndr["customer"]
    lang = agent.FROM_TMS.get(customer.get("preferred_language"), "en")
    first_name = (customer.get("name") or "").split(" ")[0]
    phone = customer.get("phone")
    awb = ndr["awb"]  # the TMS's own value from here on
    text = agent.opener(ndr["reason_code"], lang, first_name, ndr["brand"])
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
             first_name, vault.mask_phone(phone) if phone else None, vault.phone_hash(phone) if phone else None),
        )
        conn.execute(
            "INSERT INTO conversations (id, awb, state, language, tms_key_enc) VALUES (%s, %s, 'contacted', %s, %s)",
            (cid, awb, lang, vault.encrypt(tms_api_key)),
        )
        _event(conn, awb, cid, "NDR_RECEIVED", ndr["reason_code"])
        _message(conn, cid, "agent", text)
        _event(conn, awb, cid, "FIRST_MESSAGE_SENT")
    return str(cid), [text]


def handle(conversation_id: str, text: str) -> list[str]:
    try:
        cid = uuid.UUID(conversation_id)
    except ValueError:
        raise NotFound(conversation_id) from None
    with db.connect() as conn:
        conn.row_factory = dict_row
        with conn.transaction():
            conv = conn.execute(
                "SELECT c.*, s.brand FROM conversations c JOIN shipments s USING (awb) WHERE c.id = %s FOR UPDATE OF c",
                (cid,),
            ).fetchone()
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


def _decide(conn, conv: dict, text: str) -> Turn:
    lang = agent.detect_language(text) or conv["language"]
    if lang != conv["language"]:
        conn.execute("UPDATE conversations SET language = %s WHERE id = %s", (lang, conv["id"]))
        conv["language"] = lang

    def say(key, **values):
        return agent.say(key, lang, **values)

    state = conv["state"]
    if state == "writing":  # a write was confirmed but not finished (crash or a parallel message): resume it
        action = conn.execute(
            "SELECT id, payload FROM actions WHERE conversation_id = %s AND status = 'pending' ORDER BY created_at DESC LIMIT 1",
            (conv["id"],),
        ).fetchone()
        return Turn([] if action else [say("busy")], "Message while updating", action)
    if state == "resolved":
        done = conn.execute(
            "SELECT payload FROM actions WHERE conversation_id = %s AND status = 'done' ORDER BY finished_at DESC LIMIT 1",
            (conv["id"],),
        ).fetchone()
        if done:
            p = done["payload"]
            return Turn([say("already_booked", **_shown(p, lang))], "Message after resolution")
        return Turn([], "Message after resolution")
    if state == "failed":
        return Turn([say("checking")], "Message while ops check the write")
    if state in ("human", "closed", "opted_out"):
        return Turn([], "Message for the desk")

    now = now_ist()
    day_offset, slot = agent.parse_day_slot(text)
    day = date_for(day_offset, now).isoformat() if day_offset is not None else None

    if state == "confirming":
        pending = conv["pending"]
        repeats_proposal = (day in (None, pending["date"])) and (slot in (None, pending["slot"]))
        answer = agent.yes_no(text) if repeats_proposal else None
        if answer == "yes":
            action_id = uuid.uuid4()
            conn.execute(
                "INSERT INTO actions (id, conversation_id, awb, type, payload, status) VALUES (%s, %s, %s, 'reattempt', %s, 'pending')",
                (action_id, conv["id"], conv["awb"], Jsonb(pending)),
            )
            _save(conn, conv["id"], "writing", None, pending)
            _event(conn, conv["awb"], conv["id"], "CONFIRMED", f"reattempt {pending['date']} {pending['slot']}")
            return Turn([], f"Yes: confirm re-attempt {_intent(pending)}", {"id": action_id, "payload": pending})
        if answer == "no":
            _save(conn, conv["id"], "collecting", None, None)
            return Turn([say("what_change")], "No: wants to change the details")
        draft = {"date": pending["date"], "slot": pending["slot"]}  # changing the proposal
    else:
        draft = conv["draft"] or {"date": None, "slot": None}

    if day is None and slot is None:
        return Turn([say("ask_day_slot")], "Unclear")
    if day:
        draft["date"] = day
    if slot:
        draft["slot"] = slot

    if draft["date"]:
        why = problem(date.fromisoformat(draft["date"]), draft["slot"], now)
        if why:
            draft["slot" if why == "slot_passed" else "date"] = None
            _save(conn, conv["id"], "collecting", draft, None)
            return Turn([say(why)], f"Re-attempt refused: {why.replace('_', ' ')}")
        if draft["slot"]:
            pending = {"type": "reattempt", "date": draft["date"], "slot": draft["slot"]}
            _save(conn, conv["id"], "confirming", None, pending)
            _event(conn, conv["awb"], conv["id"], "PROPOSAL_MADE", f"reattempt {pending['date']} {pending['slot']}")
            return Turn([say("confirm_reattempt", **_shown(pending, lang))], f"Re-attempt: {_intent(pending)}")
    _save(conn, conv["id"], "collecting", draft, None)
    known = f"day {draft['date']}" if draft["date"] else f"slot {draft['slot']}"
    return Turn([say("ask_slot" if draft["date"] else "ask_day")], f"Re-attempt, {known} so far")


def _write_back(conn, conv: dict, action: dict) -> list[str]:
    cid, awb, p, lang = conv["id"], conv["awb"], action["payload"], conv["language"]
    tms = make_tms(vault.decrypt(conv["tms_key_enc"]))
    with conn.transaction():
        _event(conn, awb, cid, "WRITE_SENT", f"reattempt {p['date']} {p['slot']}")
    try:
        tms.reattempt(awb, p["date"], p["slot"], idempotency_key=str(action["id"]))
        status, event, detail = "done", "WRITE_OK", None
    except TMSRejected as e:
        status, event, detail = "rejected", "WRITE_REJECTED", e.code
    except TMSUnavailable:
        status, event, detail = _reconcile(tms, awb, p)

    with conn.transaction():
        conn.execute("UPDATE actions SET status = %s, detail = %s, finished_at = now() WHERE id = %s", (status, detail, action["id"]))
        _event(conn, awb, cid, event, detail)
        if status == "done":
            _save(conn, cid, "resolved", None, None, resolved=True)
            reply = agent.say("done_reattempt", lang, brand=conv["brand"], **_shown(p, lang))
        elif status == "rejected":
            _save(conn, cid, "collecting", None, None)
            reply = agent.say("rejected", lang)
        else:
            _save(conn, cid, "failed", None, p)
            _event(conn, awb, cid, "HANDED_TO_OPS", "write outcome unknown")
            reply = agent.say("checking", lang)
        _message(conn, cid, "agent", reply)
    return [reply]


def _reconcile(tms: TMS, awb: str, p: dict) -> tuple[str, str, str]:
    """The write got no answer. It may still have landed: look at the shipment before calling it failed."""
    try:
        shipment = tms.get_shipment(awb)
    except (TMSUnavailable, TMSRejected):
        return "unknown", "WRITE_UNKNOWN", "no answer from the TMS"
    if shipment.get("next_attempt") == {"date": p["date"], "slot": p["slot"]}:
        return "done", "WRITE_RECONCILED", "confirmed on the shipment"
    return "unknown", "WRITE_UNKNOWN", "not visible on the shipment"


def _shown(p: dict, lang: str) -> dict:
    return {"date": agent.show_date(date.fromisoformat(p["date"]), lang), "slot": agent.SLOT_NAMES[lang][p["slot"]]}


def _intent(p: dict) -> str:
    return f"{agent.show_date(date.fromisoformat(p['date']), 'en')} {p['slot']}"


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
