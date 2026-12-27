-- Applied by `python -m app.db`. Every statement must be safe to run again.

-- One row per TMS call in the last minute, per API key (hashed). Shared by all app instances.
CREATE TABLE IF NOT EXISTS tms_calls (
    key_hash text NOT NULL,
    at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS tms_calls_key_at ON tms_calls (key_hash, at);

-- The failed delivery as read from the TMS. No full phone number or street address is kept.
CREATE TABLE IF NOT EXISTS shipments (
    awb text PRIMARY KEY,
    ndr_id text NOT NULL UNIQUE,
    brand text NOT NULL,
    reason_code text NOT NULL,
    courier_remark text,
    attempt_no int,
    attempted_at timestamptz,
    payment_mode text,
    cod_amount int,
    city text,
    customer_first_name text,
    phone_masked text,          -- 98xxxxxx21, for the ops console
    phone_hash text,            -- keyed hash, for STOP across shipments
    created_at timestamptz NOT NULL DEFAULT now()
);

-- One chat with one customer about one shipment. The id is random and doubles as the chat link secret.
CREATE TABLE IF NOT EXISTS conversations (
    id uuid PRIMARY KEY,
    awb text NOT NULL REFERENCES shipments (awb),
    state text NOT NULL,
    language text NOT NULL DEFAULT 'en',
    draft jsonb,                -- details collected so far, e.g. {"date": "2026-12-22", "slot": null}
    pending jsonb,              -- proposal waiting for yes/no, e.g. {"type": "reattempt", "date": ..., "slot": ...}
    tms_key_enc bytea NOT NULL, -- TMS API key for this conversation, encrypted
    created_at timestamptz NOT NULL DEFAULT now(),
    resolved_at timestamptz
);

CREATE TABLE IF NOT EXISTS messages (
    id bigserial PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES conversations (id),
    sender text NOT NULL CHECK (sender IN ('customer', 'agent', 'desk', 'system')),
    text text NOT NULL,
    intent text,                -- what the agent understood, in English, for the ops console
    at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS messages_conversation ON messages (conversation_id, id);

-- Every TMS write. The id is sent as the Idempotency-Key, and is stored before the first send.
CREATE TABLE IF NOT EXISTS actions (
    id uuid PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES conversations (id),
    awb text NOT NULL,
    type text NOT NULL,
    payload jsonb NOT NULL,
    status text NOT NULL CHECK (status IN ('pending', 'done', 'rejected', 'unknown')),
    detail text,
    created_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz
);
CREATE INDEX IF NOT EXISTS actions_conversation ON actions (conversation_id);

-- The per-shipment timeline.
CREATE TABLE IF NOT EXISTS events (
    id bigserial PRIMARY KEY,
    awb text NOT NULL,
    conversation_id uuid,
    type text NOT NULL,
    detail text,
    at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS events_awb ON events (awb, id);

-- Phones that sent STOP (keyed hash), per TMS tenant (SHA-256 of its API key). Checked before any first message.
CREATE TABLE IF NOT EXISTS opt_outs (
    tenant text NOT NULL,
    phone_hash text NOT NULL,
    at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant, phone_hash)
);

-- Where a conversation came from. 'eval' = the graders' test hooks: view-only in the ops console.
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS source text NOT NULL DEFAULT 'live' CHECK (source IN ('eval', 'demo', 'live'));
-- The state to return to when the desk hands a conversation back to the agent.
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS state_before_desk text;
-- When the one reminder went out (app/jobs.py). Still silent 2 hours later = the desk's ("no_reply").
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS reminded_at timestamptz;

-- Calls to the fallback model, for cost per rescue. Tokens and cost only: no message text.
CREATE TABLE IF NOT EXISTS model_calls (
    id bigserial PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES conversations (id),
    tokens_in int NOT NULL,
    tokens_out int NOT NULL,
    cost_inr numeric NOT NULL,      -- at the paid-tier list price; the free tier charges nothing
    at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS model_calls_conversation ON model_calls (conversation_id);
