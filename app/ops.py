"""What the ops console reads and the few things the desk can do: take over, hand back, send a message."""
from psycopg.rows import dict_row

from app import db
from app.workflow import NotFound, _event, _message, parse_id

ATTENTION = """CASE WHEN c.state = 'failed' THEN 'write_unknown' WHEN c.state = 'human' THEN 'desk_active'
    WHEN c.state = 'writing' AND EXISTS (SELECT 1 FROM actions a WHERE a.conversation_id = c.id AND a.status = 'pending'
        AND a.created_at < now() - interval '10 minutes') THEN 'write_unknown'
    WHEN c.state = 'resolved' AND EXISTS (SELECT 1 FROM events e WHERE e.conversation_id = c.id AND e.type = 'CHANGE_REQUESTED'
        AND NOT EXISTS (SELECT 1 FROM events h WHERE h.conversation_id = c.id AND h.type = 'HANDBACK' AND h.id > e.id))
    THEN 'change_requested'
    WHEN c.state IN ('contacted', 'collecting', 'confirming') AND c.reminded_at < now() - interval '2 hours'
        AND NOT EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = c.id AND m.sender = 'customer'
                        AND m.at > c.reminded_at)
    THEN 'no_reply' END"""  # no_reply: one reminder, then 2 more silent hours (docs/PRD.md)
LAST_MESSAGE = "(SELECT max(m.at) FROM messages m WHERE m.conversation_id = c.id)"
FILTERS = f"""(%(state)s::text IS NULL OR c.state = %(state)s)
    AND (%(reason)s::text IS NULL OR s.reason_code = %(reason)s)
    AND (%(brand)s::text IS NULL OR s.brand = %(brand)s)
    AND (%(language)s::text IS NULL OR c.language = %(language)s)
    AND (%(attention)s::boolean IS NULL OR (({ATTENTION}) IS NOT NULL) = %(attention)s)"""
DONE = "EXISTS (SELECT 1 FROM actions a WHERE a.conversation_id = c.id AND a.status = 'done' AND a.type IN ({}))"
NO_DESK = {  # states the desk may not take over, and why
    "writing": "A TMS update is in progress; try again in a moment",
    "closed": "This conversation was closed and the customer was told we would not message again",
    "opted_out": "The customer sent STOP",
}


class Conflict(Exception):
    pass


def _with_flags(row: dict) -> dict:
    return row | {"needs_attention": row["attention_reason"] is not None, "read_only": row["source"] == "eval"}


def _filters(state, reason_code, brand, language, needs_attention) -> dict:
    return {"state": state, "reason": reason_code, "brand": brand, "language": language, "attention": needs_attention}


def conversations(state=None, reason_code=None, brand=None, language=None, needs_attention=None) -> list[dict]:
    with db.connect() as conn:
        conn.row_factory = dict_row
        rows = conn.execute(
            f"""SELECT c.id::text AS conversation_id, c.awb, s.brand, s.reason_code, c.language, c.state,
                       s.customer_first_name, s.phone_masked, {LAST_MESSAGE} AS last_message_at,
                       {ATTENTION} AS attention_reason, c.source
                FROM conversations c JOIN shipments s USING (awb)
                WHERE {FILTERS}
                ORDER BY ({ATTENTION}) IS NULL, {LAST_MESSAGE} DESC NULLS LAST
                LIMIT 200""",
            _filters(state, reason_code, brand, language, needs_attention),
        ).fetchall()
    return [_with_flags(r) for r in rows]


def metrics(state=None, reason_code=None, brand=None, language=None, needs_attention=None) -> dict:
    """Contacted = got our first message. Rescued = a re-attempt, address update or prepaid switch reached the TMS.
    Resolved = rescued, returned to seller, or STOP after being contacted. Time to resolve = first message to TMS write."""
    with db.connect() as conn:
        conn.row_factory = dict_row
        m = conn.execute(
            f"""WITH f AS (
                    SELECT c.state, c.created_at, c.resolved_at,
                           EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = c.id AND m.sender = 'agent') AS contacted,
                           EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = c.id AND m.sender = 'customer') AS replied,
                           {DONE.format("'reattempt', 'address', 'prepaid'")} AS rescued,
                           {DONE.format("'rto'")} AS returned,
                           (SELECT coalesce(sum(mc.cost_inr), 0) FROM model_calls mc WHERE mc.conversation_id = c.id) AS cost
                    FROM conversations c JOIN shipments s USING (awb) WHERE {FILTERS})
                SELECT count(*) FILTER (WHERE contacted) AS contacted,
                       count(*) FILTER (WHERE replied) AS replied,
                       count(*) FILTER (WHERE rescued OR returned OR (contacted AND state = 'opted_out')) AS resolved,
                       count(*) FILTER (WHERE rescued) AS rescued,
                       percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM resolved_at - created_at) / 60)
                           FILTER (WHERE resolved_at IS NOT NULL) AS median_minutes,
                       coalesce(sum(cost), 0) AS cost
                FROM f""",
            _filters(state, reason_code, brand, language, needs_attention),
        ).fetchone()
    cost = float(m.pop("cost"))  # model calls, at the paid-tier list price (app/llm.py)
    median = m.pop("median_minutes")
    return m | {
        "rescued_pct": m["rescued"] / m["contacted"] if m["contacted"] else 0,
        "median_minutes_to_resolve": round(median) if median is not None else None,
        "cost_inr_total": round(cost, 4),
        "cost_per_rescue_inr": round(cost / m["rescued"], 2) if m["rescued"] else None,
    }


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
