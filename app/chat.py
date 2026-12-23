"""The customer's side of a conversation: what they see, and sending a message. No login: the random conversation id is the link."""
from psycopg.rows import dict_row

from app import agent, db, workflow
from app.ops import Conflict


def view(conversation_id: str) -> dict:
    cid = workflow.parse_id(conversation_id)
    with db.connect() as conn:
        conn.row_factory = dict_row
        c = conn.execute(
            """SELECT c.state, c.language, c.pending, c.draft, s.brand, s.reason_code
               FROM conversations c JOIN shipments s USING (awb) WHERE c.id = %s""",
            (cid,),
        ).fetchone()
        if c is None:
            raise workflow.NotFound(conversation_id)
        messages = conn.execute(
            "SELECT id, sender, text, at FROM messages WHERE conversation_id = %s ORDER BY id", (cid,)
        ).fetchall()
    pending = c["pending"]
    if pending and pending["type"] == "rto":
        pending = {"type": "rto"}  # the reason is a note for the courier and ops, not for the customer
    draft_type = (c["draft"] or {}).get("type")
    return {
        "conversation_id": str(cid), "brand": c["brand"], "language": c["language"], "state": c["state"],
        "messages": messages, "pending": pending,
        "quick_replies": agent.quick_replies(c["state"], c["reason_code"], c["language"], draft_type),
    }


def send(conversation_id: str, text: str) -> dict:
    cid = workflow.parse_id(conversation_id)
    with db.connect() as conn:
        row = conn.execute("SELECT source FROM conversations WHERE id = %s", (cid,)).fetchone()
    if row is None:
        raise workflow.NotFound(conversation_id)
    if row[0] == "eval":  # graders drive these through the test hooks; nobody else may type into them
        raise Conflict("Test conversations are view-only")
    workflow.handle(conversation_id, text)
    return view(conversation_id)
