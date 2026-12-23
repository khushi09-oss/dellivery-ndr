"""30 TMS calls per minute per API key, counted in Postgres so all app instances share one budget."""
import hashlib

import psycopg

LIMIT = 30
WINDOW_SECONDS = 60


def key_hash(api_key: str) -> str:
    return hashlib.sha256(api_key.encode()).hexdigest()


def take_slot(conn: psycopg.Connection, api_key: str) -> float:
    """Record one call and return 0 if the key has a free slot, else the seconds until one frees up."""
    h = key_hash(api_key)
    with conn.transaction():
        # Serialise callers for the same key, so two instances cannot both take the last slot.
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (h,))
        conn.execute(
            "DELETE FROM tms_calls WHERE key_hash = %s AND at <= now() - make_interval(secs => %s)",
            (h, WINDOW_SECONDS),
        )
        count, wait = conn.execute(
            "SELECT count(*), extract(epoch FROM min(at) + make_interval(secs => %s) - now())"
            " FROM tms_calls WHERE key_hash = %s",
            (WINDOW_SECONDS, h),
        ).fetchone()
        if count < LIMIT:
            conn.execute("INSERT INTO tms_calls (key_hash) VALUES (%s)", (h,))
            return 0
    return max(float(wait), 0.05)
