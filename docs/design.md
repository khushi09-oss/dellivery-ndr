# Technical design

Stack: FastAPI, Postgres, React. One deployable app.

## Modules
tms/ (only code that calls the TMS), workflow/ (state machine), agent/ (language, extraction, replies), api/ (chat, ops, eval), jobs/ (poll, remind), web/.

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
30 req/min per key: one limiter per key. Honour Retry-After.
Poll all pages; webhook is a bonus signal because it drops events. Dedupe on ndr_id.
Check /v1/pincodes before writing an address.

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
