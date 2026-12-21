import os

import psycopg


def connect() -> psycopg.Connection:
    """Open a short-lived connection. On Vercel use Neon's pooled URL, so this stays cheap."""
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5)
