import logging
import os

import psycopg
from fastapi import Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import db, workflow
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
    cid, texts = workflow.start(body.awb, body.tms_api_key)
    return {"conversation_id": cid, "messages": [{"text": t} for t in texts]}


@app.post("/api/eval/conversations/{conversation_id}/messages", dependencies=[Depends(eval_enabled)])
def eval_message(conversation_id: str, body: CustomerMessage):
    return {"messages": [{"text": t} for t in workflow.handle(conversation_id, body.text)]}
