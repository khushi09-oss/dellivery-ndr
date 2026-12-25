import hmac
import logging
import os
import time
from pathlib import Path
from typing import Literal

import psycopg
from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import chat, db, demo, jobs, ops, vault, workflow
from app.tms import TMSRejected, TMSUnavailable

# httpx2 logs every request URL at INFO; URLs carry AWBs and pincodes, which must not reach logs.
logging.getLogger("httpx2").setLevel(logging.WARNING)

app = FastAPI(title="Dellivery NDR Rescue")
CODES = {401: "UNAUTHORIZED", 404: "NOT_FOUND", 409: "CONFLICT", 429: "DEMO_LIMIT"}


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


@app.exception_handler(StarletteHTTPException)
def http_error(_, exc):
    return error(exc.status_code, CODES.get(exc.status_code, "ERROR"), str(exc.detail))


@app.exception_handler(RequestValidationError)
def invalid_input(_, exc):  # messages only, never the submitted values (they may hold a TMS key)
    return error(422, "INVALID_INPUT", "; ".join(f"{'.'.join(map(str, e['loc'][1:]))}: {e['msg']}" for e in exc.errors()))


@app.exception_handler(workflow.NotFound)
def not_found(_, exc):
    return error(404, "NOT_FOUND", "No such shipment or conversation")


@app.exception_handler(ops.Conflict)
def conflict(_, exc):
    return error(409, "CONFLICT", str(exc))


@app.exception_handler(chat.Limit)
def limit(_, exc):
    return error(429, exc.code, str(exc))


@app.exception_handler(demo.Unavailable)
def demo_off(_, exc):
    return error(503, "DEMO_UNAVAILABLE", str(exc))


@app.exception_handler(TMSUnavailable)
def tms_down(_, exc):
    return error(503, "TMS_UNAVAILABLE", "The TMS did not answer in time; try again")


@app.exception_handler(TMSRejected)
def tms_refused(_, exc):
    return error(502, "TMS_REJECTED", f"The TMS refused the request ({exc.code})")


@app.get("/api/health")
def health():
    try:
        with db.connect() as conn:
            conn.execute("SELECT 1")
    except psycopg.OperationalError:
        return JSONResponse({"ok": False, "db": "unreachable"}, status_code=503)
    return {"ok": True, "db": "ok"}


# Test hooks: the contract is fixed by the brief. Off unless ENABLE_EVAL_API=true.

def eval_enabled():
    if os.environ.get("ENABLE_EVAL_API", "").lower() != "true":
        raise HTTPException(404, "Not found")


class StartConversation(BaseModel):
    awb: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")  # it becomes part of TMS URLs
    tms_api_key: str = Field(min_length=1, max_length=256, repr=False)


class CustomerMessage(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@app.post("/api/eval/conversations", dependencies=[Depends(eval_enabled)])
def eval_start(body: StartConversation):
    cid, texts = workflow.start(body.awb, body.tms_api_key, "eval")
    return {"conversation_id": cid, "messages": [{"text": t} for t in texts]}


@app.post("/api/eval/conversations/{conversation_id}/messages", dependencies=[Depends(eval_enabled)])
def eval_message(conversation_id: str, body: CustomerMessage):
    return {"messages": [{"text": t} for t in workflow.handle(conversation_id, body.text)]}


# Customer chat. No login: the conversation id is a random UUID, so the link is the secret.

@app.get("/api/chat/{conversation_id}")
def chat_view(conversation_id: str):
    return chat.view(conversation_id)


@app.post("/api/chat/{conversation_id}/messages")
def chat_send(conversation_id: str, body: CustomerMessage):
    return chat.send(conversation_id, body.text)


# Demo for judges. The ops passcode is shown on the start page on purpose (sandbox data; judges have nobody to ask).

ReasonCode = Literal["CUSTOMER_NOT_REACHABLE", "FUTURE_DELIVERY_REQUESTED", "ADDRESS_ISSUE", "COD_NOT_READY", "CUSTOMER_REFUSED"]
Language = Literal["en", "hinglish", "hi", "ta"]


class StartDemo(BaseModel):
    reason_code: ReasonCode
    language: Language


@app.post("/api/demo/conversations")
def demo_start(body: StartDemo):
    return {"conversation_id": demo.start(body.reason_code, body.language)}


@app.get("/api/demo/info")
def demo_info():
    return {"ops_passcode": os.environ.get("OPS_PASSWORD") or None}


# Ops console. One shared passcode (OPS_PASSWORD); the session is a signed, HttpOnly cookie.
# No login rate limit: the passcode is shown on the public demo page on purpose, so guessing gains nothing.

SESSION_COOKIE = "ops_session"
SESSION_SECONDS = 12 * 3600
States = Literal["contacted", "collecting", "confirming", "writing", "resolved", "failed", "human", "closed", "opted_out"]


class Login(BaseModel):
    passcode: str = Field(min_length=1, max_length=200, repr=False)


def ops_user(ops_session: str | None = Cookie(None)):
    if not vault.ops_session_valid(ops_session, os.environ.get("OPS_PASSWORD", "")):
        raise HTTPException(401, "Log in with the ops passcode")


@app.post("/api/ops/login", status_code=204)
def ops_login(body: Login):
    expected = os.environ.get("OPS_PASSWORD", "")
    # An empty OPS_PASSWORD never matches: the passcode sent must be at least 1 character.
    if not hmac.compare_digest(body.passcode.encode(), expected.encode()):
        raise HTTPException(401, "Wrong passcode")
    r = Response(status_code=204)
    token = vault.ops_session(expected, int(time.time()) + SESSION_SECONDS)
    r.set_cookie(SESSION_COOKIE, token, max_age=SESSION_SECONDS, path="/api/ops", httponly=True, secure=True, samesite="strict")
    return r


def ops_filters(
    state: States | None = None,
    reason_code: str | None = Query(None, max_length=64),
    brand: str | None = Query(None, max_length=100),
    language: Language | None = None,
    needs_attention: bool | None = None,
):
    return {"state": state, "reason_code": reason_code, "brand": brand, "language": language, "needs_attention": needs_attention}


@app.get("/api/ops/conversations", dependencies=[Depends(ops_user)])
def ops_list(filters: dict = Depends(ops_filters)):
    return {"items": ops.conversations(**filters)}


@app.get("/api/ops/metrics", dependencies=[Depends(ops_user)])
def ops_metrics(filters: dict = Depends(ops_filters)):
    return ops.metrics(**filters)


@app.get("/api/ops/conversations/{conversation_id}", dependencies=[Depends(ops_user)])
def ops_detail(conversation_id: str):
    return ops.detail(conversation_id)


@app.post("/api/ops/conversations/{conversation_id}/takeover", dependencies=[Depends(ops_user)])
def ops_takeover(conversation_id: str):
    return ops.desk(conversation_id, "takeover")


@app.post("/api/ops/conversations/{conversation_id}/handback", dependencies=[Depends(ops_user)])
def ops_handback(conversation_id: str):
    return ops.desk(conversation_id, "handback")


@app.post("/api/ops/conversations/{conversation_id}/messages", dependencies=[Depends(ops_user)])
def ops_message(conversation_id: str, body: CustomerMessage):
    return ops.desk(conversation_id, "message", body.text)


@app.post("/api/jobs/run")
def run_jobs(authorization: str = Header("")):
    # Two timers call this: Vercel Schedules (vercel.json) sends CRON_SECRET,
    # .github/workflows/jobs.yml sends JOB_SECRET. An unset or empty secret lets nobody in.
    secrets = [s for s in (os.environ.get("JOB_SECRET"), os.environ.get("CRON_SECRET")) if s]
    if not any(hmac.compare_digest(authorization.encode(), f"Bearer {s}".encode()) for s in secrets):
        raise HTTPException(401, "Unauthorized")
    return jobs.run() or {"skipped": "another run is still going"}


@app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
def api_not_found(rest: str):
    # Without this, an unknown /api address opened like a page would get the website instead of a JSON 404.
    raise HTTPException(404, "Not Found")


# The built website (web/dist). Deep links like /chat/<id> get index.html; /api/* routes always win.
# On Vercel these files are served from the CDN. check_dir=False: tests and the API run without a build.
app.frontend("/", directory=Path(__file__).parent.parent / "web" / "dist", fallback="index.html", check_dir=False)
