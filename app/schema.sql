-- Applied by `python -m app.db`. Every statement must be safe to run again.

-- One row per TMS call in the last minute, per API key (hashed). Shared by all app instances.
CREATE TABLE IF NOT EXISTS tms_calls (
    key_hash text NOT NULL,
    at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS tms_calls_key_at ON tms_calls (key_hash, at);
