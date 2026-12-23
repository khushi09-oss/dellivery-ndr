import os
from pathlib import Path

import psycopg


def connect() -> psycopg.Connection:
    """Open a short-lived connection. On Vercel use Neon's pooled URL, so this stays cheap."""
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5, prepare_threshold=None)


def migrate() -> None:
    """Create missing tables. Safe to run on every deploy."""
    with connect() as conn:
        conn.execute((Path(__file__).parent / "schema.sql").read_text())


if __name__ == "__main__":
    migrate()
