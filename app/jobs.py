"""The job the timers run (POST /api/jobs/run; Vercel every 15 min, GitHub as backup): remind, retry opt-outs, start chats for new NDRs."""
import math
import os
import time
from datetime import datetime, timedelta, timezone

from app import agent, db, vault, workflow
from app.tms import TMSRejected, TMSUnavailable

LOCK_ID = 7310001  # Postgres advisory lock: one run at a time, across all app instances
NEW_WINDOW = timedelta(hours=24)  # older NDRs are left to the desk (user's choice, 24 Dec 2026)
DEADLINE_SECONDS = 240  # under Vercel's 300 s; whatever is left waits for the next run
OPT_OUT_RETRIES_PER_RUN = 20


def run() -> dict | None:
    """None if another run holds the lock."""
    with db.connect() as lock, lock.transaction():
        if not lock.execute("SELECT pg_try_advisory_xact_lock(%s)", (LOCK_ID,)).fetchone()[0]:
            return None
        deadline = time.monotonic() + DEADLINE_SECONDS
        key = os.environ.get("TMS_API_KEY")
        return {
            "reminded": _remind(),  # database only, so it never waits behind a slow TMS
            "opt_outs_retried": _retry_opt_outs(deadline),
            "writes_resumed": _resume_writes(deadline),
            "started": _poll(key, deadline) if key else 0,
        }


def _remind() -> int:
    """One reminder when the agent spoke last and nothing happened for 2 hours. ops.ATTENTION hands it over after."""
    with db.connect() as conn, conn.transaction():
        rows = conn.execute(
            """UPDATE conversations c SET reminded_at = now() FROM shipments s
               WHERE s.awb = c.awb AND c.state IN ('contacted', 'collecting', 'confirming') AND c.reminded_at IS NULL
                 AND (SELECT m.sender FROM messages m WHERE m.conversation_id = c.id ORDER BY m.id DESC LIMIT 1) = 'agent'
                 AND (SELECT max(m.at) FROM messages m WHERE m.conversation_id = c.id) < now() - interval '2 hours'
               RETURNING c.id, c.awb, c.language, s.brand"""
        ).fetchall()
        for cid, awb, lang, brand in rows:
            workflow._message(conn, cid, "agent", agent.say("reminder", lang, brand=brand))
            workflow._event(conn, awb, cid, "REMINDER_SENT")
    return len(rows)


def _retry_opt_outs(deadline: float) -> int:
    """STOP was acknowledged, but the TMS never confirmed the opt-out. Send it again with the same key."""
    with db.connect() as conn:
        rows = conn.execute(
            """SELECT a.id, a.conversation_id, a.awb, c.tms_key_enc FROM actions a
               JOIN conversations c ON c.id = a.conversation_id
               WHERE a.type = 'opt_out'
                 AND (a.status = 'unknown' OR (a.status = 'pending' AND a.created_at < now() - interval '5 minutes'))
               ORDER BY a.created_at LIMIT %s""",
            (OPT_OUT_RETRIES_PER_RUN,),
        ).fetchall()
    tried = 0
    for action_id, cid, awb, key_enc in rows:
        if time.monotonic() > deadline:
            break
        tried += 1
        try:
            workflow.make_tms(vault.decrypt(key_enc)).opt_out(awb, idempotency_key=str(action_id))
            status, event, detail = "done", "WRITE_OK", "opt-out confirmed on retry"
        except TMSRejected as e:
            status, event, detail = "rejected", "WRITE_REJECTED", e.code
        except TMSUnavailable:
            continue  # still no answer: next run
        with db.connect() as conn, conn.transaction():
            conn.execute("UPDATE actions SET status = %s, detail = %s, finished_at = now() WHERE id = %s",
                         (status, detail, action_id))
            workflow._event(conn, awb, cid, event, detail)
    return tried


def _resume_writes(deadline: float) -> int:
    """Chats whose write was confirmed but cut off (state 'writing' for minutes): finish it with the same key."""
    with db.connect() as conn:
        rows = conn.execute(
            """SELECT DISTINCT c.id FROM conversations c JOIN actions a ON a.conversation_id = c.id
               WHERE c.state = 'writing' AND a.status = 'pending' AND a.type <> 'opt_out'
                 AND a.created_at < now() - interval '2 minutes' LIMIT 20"""
        ).fetchall()
    done = 0
    for (cid,) in rows:
        if time.monotonic() > deadline:
            break
        workflow.resume(str(cid))
        done += 1
    return done


def _poll(key: str, deadline: float) -> int:
    """Start a chat for each new NDR. Reads from the last page back, stopping at a page with nothing from the last
    24 hours. A page that fails ends this run; the next run reads it again (stopping at a page with nothing *new*
    would skip the older pages a failed run never reached)."""
    tms = workflow.make_tms(key)
    first = tms.ndr_page(1)
    cutoff = datetime.now(timezone.utc) - NEW_WINDOW
    started = 0
    for page in range(max(1, math.ceil(first["total"] / first["per_page"])), 0, -1):
        if time.monotonic() > deadline:
            break
        try:
            ndrs = (first if page == 1 else tms.ndr_page(page))["data"]
        except TMSUnavailable:
            break
        recent = [n for n in ndrs if not n.get("attempted_at") or datetime.fromisoformat(n["attempted_at"]) > cutoff]
        with db.connect() as conn:
            known = {r[0] for r in conn.execute("SELECT ndr_id FROM shipments WHERE ndr_id = ANY(%s)",
                                                ([n["ndr_id"] for n in recent],))}
        if not recent:
            break
        for ndr in (n for n in recent if n["ndr_id"] not in known):
            workflow.open_conversation(ndr, key, "live")
            started += 1
    return started
