"""What the ops console reads and the few things the desk can do: take over, hand back, send a message."""
from psycopg.rows import dict_row

from app import db
from app.workflow import NotFound, _event, _message, parse_id

ATTENTION = "CASE c.state WHEN 'failed' THEN 'write_unknown' WHEN 'human' THEN 'desk_active' END"
LAST_MESSAGE = "(SELECT max(m.at) FROM messages m WHERE m.conversation_id = c.id)"
NO_DESK = {  # states the desk may not take over, and why
    "writing": "A TMS update is in progress; try again in a moment",
    "closed": "This conversation was closed and the customer was told we would not message again",
    "opted_out": "The customer sent STOP",
}


class Conflict(Exception):
    pass


def _with_flags(row: dict) -> dict:
    return row | {"needs_attention": row["attention_reason"] is not None, "read_only": row["source"] == "eval"}


def conversations(state=None, reason_code=None, brand=None, language=None, needs_attention=None) -> list[dict]:
    with db.connect() as conn:
        conn.row_factory = dict_row
        rows = conn.execute(
            f"""SELECT c.id::text AS conversation_id, c.awb, s.brand, s.reason_code, c.language, c.state,
                       s.customer_first_name, s.phone_masked, {LAST_MESSAGE} AS last_message_at,
                       {ATTENTION} AS attention_reason, c.source
                FROM conversations c JOIN shipments s USING (awb)
                WHERE (%(state)s::text IS NULL OR c.state = %(state)s)
                  AND (%(reason)s::text IS NULL OR s.reason_code = %(reason)s)
                  AND (%(brand)s::text IS NULL OR s.brand = %(brand)s)
                  AND (%(language)s::text IS NULL OR c.language = %(language)s)
                  AND (%(attention)s::boolean IS NULL OR (({ATTENTION}) IS NOT NULL) = %(attention)s)
                ORDER BY ({ATTENTION}) IS NULL, {LAST_MESSAGE} DESC NULLS LAST
                LIMIT 200""",
            {"state": state, "reason": reason_code, "brand": brand, "language": language, "attention": needs_attention},
        ).fetchall()
    return [_with_flags(r) for r in rows]


def detail(conversation_id: str) -> dict:
    cid = parse_id(conversation_id)
    with db.connect() as conn:
        conn.row_factory = dict_row
        c = conn.execute(
            f"""SELECT c.id::text AS conversation_id, c.source, c.state, c.language, c.pending,
                       s.customer_first_name, s.phone_masked, {ATTENTION} AS attention_reason,
                       s.awb, s.brand, s.reason_code, s.courier_remark, s.attempt_no, s.cod_amount, s.payment_mode
                FROM conversations c JOIN shipments s USING (awb) WHERE c.id = %s""",
            (cid,),
        ).fetchone()
        if c is None:
            raise NotFound(conversation_id)
        messages = conn.execute(
            "SELECT id, sender, text, at, intent FROM messages WHERE conversation_id = %s ORDER BY id", (cid,)
        ).fetchall()
        timeline = conn.execute(
            "SELECT type, detail, at FROM events WHERE conversation_id = %s ORDER BY id", (cid,)
        ).fetchall()
    shipment = {k: c.pop(k) for k in ("awb", "brand", "reason_code", "courier_remark", "attempt_no", "cod_amount", "payment_mode")}
    return _with_flags(c) | {"shipment": shipment, "messages": messages, "timeline": timeline}


def desk(conversation_id: str, action: str, text: str | None = None) -> dict:
    """action: 'takeover', 'handback' or 'message' (a message takes over first if needed)."""
    cid = parse_id(conversation_id)
    with db.connect() as conn:
        conn.row_factory = dict_row
        with conn.transaction():  # the same row lock the agent takes, so the two never act at once
            c = conn.execute("SELECT awb, state, source, state_before_desk FROM conversations WHERE id = %s FOR UPDATE", (cid,)).fetchone()
            if c is None:
                raise NotFound(conversation_id)
            if c["source"] == "eval":
                raise Conflict("Test conversations are view-only")
            if action == "handback":
                if c["state"] == "human":
                    conn.execute("UPDATE conversations SET state = state_before_desk, state_before_desk = NULL WHERE id = %s", (cid,))
                    _event(conn, c["awb"], cid, "HANDBACK")
            else:
                if c["state"] in NO_DESK:
                    raise Conflict(NO_DESK[c["state"]])
                if c["state"] != "human":
                    conn.execute("UPDATE conversations SET state = 'human', state_before_desk = state WHERE id = %s", (cid,))
                    _event(conn, c["awb"], cid, "TAKEOVER")
                if text:
                    _message(conn, cid, "desk", text)
                    _event(conn, c["awb"], cid, "DESK_MESSAGE")
    return detail(conversation_id)
