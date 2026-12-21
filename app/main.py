import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app import db

app = FastAPI(title="Dellivery NDR Rescue")


@app.get("/api/health")
def health():
    try:
        with db.connect() as conn:
            conn.execute("SELECT 1")
    except psycopg.OperationalError:
        return JSONResponse({"ok": False, "db": "unreachable"}, status_code=503)
    return {"ok": True, "db": "ok"}
