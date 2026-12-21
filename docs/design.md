# Technical design

Stack: FastAPI, Postgres, React. One deployable app.

## Modules
Python code lives in the `app/` package (a top-level `api/` folder means something else on Vercel): app/tms/ (only code that calls the TMS), workflow/ (state machine), agent/ (language, extraction, replies), api/ (chat, ops, eval), jobs/ (poll, remind). Frontend in web/.

## States
new -> contacted -> collecting -> confirming -> writing -> resolved
Side states: human, closed, opted_out, failed.

## Tables
shipments(awb, ndr_id, reason, state, language, tenant)
messages(conversation_id, sender, text, at)
actions(id, awb, type, payload, status, attempts)
events(awb, type, detail, at)
opt_outs(phone_hash, at)
jobs(type, awb, run_at, done_at)

## Write-back
1. On confirmation, insert an actions row. Its id is the Idempotency-Key.
2. Send. Retry 5xx and timeouts with the same key and body.
3. If still unclear, GET the shipment and check its timeline.
4. If still unclear, mark failed, tell the customer it is being checked, alert ops.
A changed choice is a new row. Lock per conversation.

## TMS
30 req/min per key: one limiter per key, counted in Postgres (`tms_calls`) so every Vercel instance shares it. Honour Retry-After.
Poll all pages; webhook is a bonus signal because it drops events. Dedupe on ndr_id.
Check /v1/pincodes before writing an address.

Client: `app/tms/` is the only code that calls the TMS. Retries 5xx, timeouts and dropped connections up to 5 attempts with jittered backoff; waits Retry-After on 429; never retries other 4xx; a single call waits at most 90 s in total, then raises `TMSUnavailable` (for a write: outcome unknown, reconcile).

Observed in the sandbox (probed 21 Dec 2026):
- Reads also fail with `500 {"error":{"code":"INTERNAL","message":"Upstream timeout"}}`; retry them too.
- Writes return the shipment (`status`, `next_attempt`, `address`, `payment_mode`, `payment_link`, `opted_out`).
- Same Idempotency-Key twice: one booking; the second call returns the first result. A different body with the same key is ignored, so a changed choice needs a new key (new `actions` row).
- `GET /v1/shipments/{awb}` timeline events look like `{"at","event":"REATTEMPT_SCHEDULED","detail":"2026-12-22 evening: <note>"}`; use them to reconcile a lost write.
- Validation errors are 422 with codes, e.g. `BAD_DATE` ("date must be between <today> and <today+3>"), `BAD_SLOT`.
- Pincode check: `{"pincode","valid","serviceable"}`; e.g. 41102 invalid, 999999 valid but not serviceable.
- No rate-limit headers on successful responses.

## Privacy
No phone or address goes to a third-party model or into logs.
Detect STOP and address replies locally, before any model call. Mask names and numbers.
Model output is a proposed intent; code validates it.

## Test hooks (exact, behind an env flag)
POST /api/eval/conversations {"awb","tms_api_key"}
  -> {"conversation_id","messages":[{"text"}]}
POST /api/eval/conversations/{id}/messages {"text"}
  -> {"messages":[{"text"}]}, only after any write-back finishes
Never log tms_api_key.

## Open questions
Does the sandbox dedupe as documented? Which model, at what cost? How is address language handled without a model?
