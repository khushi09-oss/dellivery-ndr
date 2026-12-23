"""Outcome accuracy on the sample conversations (G1).

Plays every conversation through the eval hooks against an in-memory fake TMS and compares what was
written with the gold outcome. Runs offline in seconds; no TMS key or model calls needed.

    uv run --env-file .env python -m scripts.eval_samples path/to/sample_conversations.jsonl [--show-failures]
"""
import collections
import json
import os
import sys
from datetime import date, datetime, timedelta

from fastapi.testclient import TestClient

from app import db, workflow
from app.main import app
from app.slots import IST
from app.tms import TMS
from tests.fake_tms import BASE, FakeTMS

NOW = datetime(2026, 12, 21, 10, 0, tzinfo=IST)  # a Monday morning, so +1..+3 days are all bookable
TODAY = NOW.date()
NO_WRITE = {"no_reply", "close_politely", "redirect", "no_promise"}


def norm(text):
    return " ".join(str(text or "").lower().replace(",", " ").split())


END_STATE = {"close_politely": "closed", "opt_out": "opted_out"}


def judge(gold: dict, applied: list, state: str) -> str | None:
    """None if the TMS (and the conversation) ended up as the gold outcome says, else why not."""
    action = gold["action"]
    if action in END_STATE and state != END_STATE[action]:
        return f"state {state}, want {END_STATE[action]}"
    kinds = [kind for _, kind, _ in applied]
    if action in NO_WRITE:
        return None if not applied else f"wrote {kinds}"
    want = {"reattempt": "reattempt", "address_update": "address", "prepaid": "payment-mode", "rto": "rto", "opt_out": "opt-out"}[action]
    if kinds != [want]:
        return f"wrote {kinds}, want [{want}]"
    body = applied[0][2]
    if action == "reattempt":
        want_body = {"date": (TODAY + timedelta(days=gold["day_offset"])).isoformat(), "slot": gold["slot"]}
        return None if body == want_body else f"wrote {body}, want {want_body}"
    if action == "address_update":
        diffs = [f"{k}: {body.get(k)!r} != {gold[k]!r}" for k in ("line1", "landmark", "pincode") if norm(body.get(k)) != norm(gold[k])]
        return "; ".join(diffs) or None
    return None


def run(path: str, show_failures: bool) -> float:
    os.environ["ENABLE_EVAL_API"] = "true"
    workflow.now_ist = lambda: NOW
    client = TestClient(app)
    rows = [json.loads(line) for line in open(path, encoding="utf-8")]
    by_action, by_lang, failures = collections.Counter(), collections.Counter(), []
    totals_action, totals_lang = collections.Counter(), collections.Counter()
    for conv in rows:
        fake = FakeTMS(today=TODAY)
        workflow.make_tms = lambda key, fake=fake: TMS(BASE, key, transport=fake.transport(), sleep=lambda s: None)
        lang = {"hinglish": None}.get(conv["language"], conv["language"])
        awb = fake.add_ndr(reason=conv["reason_code"], language=lang)
        r = client.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": fake.key}).json()
        transcript = [("agent", m["text"]) for m in r["messages"]]
        for turn in conv["customer_turns"]:
            transcript.append(("customer", turn))
            reply = client.post(f"/api/eval/conversations/{r['conversation_id']}/messages", json={"text": turn}).json()
            transcript += [("agent", m["text"]) for m in reply.get("messages", [])]
        with db.connect() as conn:
            state = conn.execute("SELECT state FROM conversations WHERE id = %s", (r["conversation_id"],)).fetchone()[0]
        why = judge(conv["gold"], fake.applied, state)
        action = conv["gold"]["action"]
        totals_action[action] += 1
        totals_lang[conv["language"]] += 1
        if why is None:
            by_action[action] += 1
            by_lang[conv["language"]] += 1
        else:
            failures.append((conv["conversation_id"], action, conv["language"], why, transcript))
    passed = sum(by_action.values())
    print(f"Outcome accuracy: {passed}/{len(rows)} = {passed / len(rows):.1%}")
    for name, got, tot in [("action", by_action, totals_action), ("language", by_lang, totals_lang)]:
        print(f"by {name}: " + ", ".join(f"{k} {got[k]}/{tot[k]}" for k in sorted(tot)))
    if show_failures:
        for cid, action, lang, why, transcript in failures:
            print(f"\n{cid} [{action}, {lang}] {why}")
            for who, text in transcript:
                print(f"   {who:8} {text}")
    return passed / len(rows)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    run(sys.argv[1], "--show-failures" in sys.argv)
