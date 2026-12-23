"""Demo for judges: a fresh failed delivery in our own sandbox tenant (TMS_API_KEY), then the normal conversation."""
import os
import uuid

from app import db, workflow
from app.chat import Limit

DAILY_LIMIT = 200  # demo conversations per day, India time; each uses a few of our 30 TMS calls a minute
TMS_LANGUAGE = {"en": "en", "hinglish": "hi", "hi": "hi", "ta": "ta"}  # the sandbox has no Hinglish


class Unavailable(Exception):
    pass


def start(reason_code: str, language: str) -> str:
    key = os.environ.get("TMS_API_KEY")
    if not key:
        raise Unavailable("The demo is not set up on this server")
    with db.connect() as conn:
        today = conn.execute(
            """SELECT count(*) FROM conversations WHERE source = 'demo'
               AND created_at >= date_trunc('day', now() AT TIME ZONE 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata'"""
        ).fetchone()[0]
    # ponytail: count, then create, without a lock: two judges at the same moment can pass 200 by one. Harmless.
    if today >= DAILY_LIMIT:
        raise Limit("DEMO_LIMIT", "Today's demo limit is reached; please try again tomorrow")
    ndr = workflow.make_tms(key).create_sandbox_ndr(
        reason_code, TMS_LANGUAGE[language], "Asha Verma", idempotency_key=str(uuid.uuid4())
    )
    cid, _ = workflow.start(ndr["awb"], key, "demo", language=language)
    return cid
