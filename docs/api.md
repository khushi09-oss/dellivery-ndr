# API contract

Owned by the backend. The UI builds against this. Status: **built** = exists and is tested; **planned** = shape agreed, not built yet.
All paths are under `/api`. JSON in and out. Times are ISO 8601 UTC; the UI shows them in IST.

## Shared shapes

```
Message    {id, sender: "customer"|"agent"|"desk"|"system", text, at, intent?}
           intent: English summary of what the agent understood from a customer message, e.g. "Re-attempt: tomorrow evening" (ops views only)
Pending    {type: "reattempt"|"address"|"prepaid"|"rto", ...fields} | null
           reattempt: {date: "2026-12-22", slot: "morning"|"afternoon"|"evening"}
           address:   {line1, landmark, city, pincode}
           prepaid:   {}            rto: {reason}   (`reason` is an internal English note for the TMS and ops: the chat shows a fixed line in its own language instead)
QuickReply {label, value}   both in the chat's language and equal, so the customer bubble shows what was sent; sending `value` as the message text is always understood. When `state` is `confirming`: [0] = yes, [1] = change
```

Conversation states: `contacted` (first message sent, waiting), `collecting` (some details known), `confirming` (Pending shown, waiting for yes/no), `writing` (TMS update in progress), `resolved`, `failed` (TMS outcome unknown, ops must check), `human` (desk has taken over), `closed` (refusal or abuse, politely ended), `opted_out` (STOP).
`attention_reason`: `"no_reply"` (the one reminder went out 2+ hours ago and the customer has not written since; state stays `contacted`/`collecting`/`confirming`; built), `"write_unknown"` (state `failed`, or `writing` for more than 10 minutes), `"desk_active"` (state `human`), `"change_requested"` (state `resolved`; the customer asked to change an update the TMS already has, and the desk has not handed back since) or `null`. `needs_attention` = `attention_reason` is not null.

## Test hooks (exact contract from the brief; enabled only when `ENABLE_EVAL_API=true`, otherwise 404)

- `POST /api/eval/conversations` `{"awb", "tms_api_key"}` → `{"conversation_id", "messages": [{"text"}]}` (built)
- `POST /api/eval/conversations/{id}/messages` `{"text"}` → `{"messages": [{"text"}]}`, returned only after any TMS write-back finished (built)

## Customer chat (no login; the conversation id is a random UUID, so the link is the secret)

- `GET /api/chat/{conversation_id}` → `{conversation_id, brand, language, state, messages: [Message without intent], quick_replies: [QuickReply] | null, pending: Pending}` (built)
- `POST /api/chat/{conversation_id}/messages` `{"text"}` (1–2000 characters) → same shape as GET, after the agent has acted, including any TMS write-back (built). 409 `CONFLICT` for test (eval) conversations: they can be viewed, not written to.
- Quick replies: `confirming` → [yes, change]. `contacted`/`collecting` → day buttons (first bookable day morning and evening, second bookable day morning); `COD_NOT_READY` → pay online, first day morning, first day evening, return it; `CUSTOMER_REFUSED` → first day morning, first day evening, return it. Bookable days are 1-3 days ahead and never Sunday; labels say "Tomorrow" or "Day after tomorrow", or the weekday for 3 days ahead (e.g. on a Friday: "Tomorrow morning", "Tomorrow evening", "Monday morning"). `null` for `ADDRESS_ISSUE`, while an address is being typed, and in every other state. A test sends every button in every language and checks it is understood as what it says.
- In the chat, a `rto` pending is just `{"type": "rto"}`: the reason stays with ops.
- Live updates: poll the GET every 3 s while the tab is visible. No SSE/WebSockets (serverless time limits).

## Ops console (passcode = `OPS_PASSWORD`)

- `POST /api/ops/login` `{"passcode"}` → 204 and a session cookie (`ops_session`: HttpOnly, Secure, SameSite=Strict, path `/api/ops`, 12 hours; changing `OPS_PASSWORD` ends all sessions); 401 if wrong (built)
- `GET /api/ops/conversations?state=&reason_code=&brand=&language=&needs_attention=true` → `{items: [{conversation_id, awb, brand, reason_code, language, state, customer_first_name, phone_masked, last_message_at, needs_attention, attention_reason, source, read_only}]}`, ordered needs_attention first, then last_message_at newest first, at most 200 items, no paging (built)
- `GET /api/ops/conversations/{id}` → `{conversation_id, source, read_only, state, language, pending, customer_first_name, phone_masked, needs_attention, attention_reason, shipment: {awb, brand, reason_code, courier_remark, attempt_no, cod_amount, payment_mode}, messages: [Message], timeline: [{type, detail (string or null), at}]}` (built)
- `POST /api/ops/conversations/{id}/takeover`, `/handback`, `/messages {"text"}` → the detail shape (built)
  409 `CONFLICT` (with a reason in `message`) for eval conversations, and for takeover or desk messages while a TMS update is running (`writing`), after a polite close (`closed`) or after STOP (`opted_out`). A customer's STOP still works while the desk has the chat.
  Hand back returns the conversation to the state it had before takeover (resolved/closed/opted_out stay as they are).
  `source` is `"eval"` (created by the graders' test hooks), `"demo"` or `"live"`. Eval conversations are `read_only: true`: visible, but takeover, hand back and desk messages return 409 `CONFLICT`, so nobody can interfere with an automated test in progress.
  A desk message takes over automatically if the desk had not taken over yet, so the agent never answers at the same time.
- `GET /api/ops/metrics` (same filters as the list) → `{contacted, replied, resolved, rescued, rescued_pct, median_minutes_to_resolve, cost_inr_total, cost_per_rescue_inr}` (built)
  Cost = model fallback calls in the filtered conversations, at the Gemini paid-tier list price (the free tier charges nothing); per rescue = cost / rescued.
  Contacted = got our first message (a number that sent STOP earlier is never contacted). Replied = the customer wrote at least once. A write counts only once the TMS confirmed it (an unconfirmed write waiting for ops is not a rescue). `rescued_pct` is a fraction (0 to 1; 0 when nobody was contacted). `median_minutes_to_resolve`: first message to confirmed TMS write, whole minutes, over rescues and returns; `null` if none. `cost_inr_total` is 0 until the model fallback exists; `cost_per_rescue_inr` is `null` when nothing was rescued.
  **Rescued** (confirmed by the user) = resolved with a TMS write that keeps the parcel moving to the customer (re-attempt, address update or switch to prepaid). RTO and opt-out are resolved but not rescued. `rescued_pct = rescued / contacted`. Cost per rescue = model spend / rescued.
- Poll list and metrics every 5 s while visible.

## Demo

- `POST /api/demo/conversations` `{"reason_code", "language"}` → `{conversation_id}`: creates a fresh NDR in our own sandbox tenant (`TMS_API_KEY`, `POST /v1/sandbox/ndr`) and starts the conversation, so judges can try the chat at `/chat/{conversation_id}` (built). `reason_code` is one of the 5 TMS reason codes; `language` is en, hinglish, hi or ta. At most 200 demo conversations per day (India time): then 429 `DEMO_LIMIT`, before the sandbox is touched. 503 `DEMO_UNAVAILABLE` if `TMS_API_KEY` is not set. The sandbox gives every created NDR the same phone number, so demo conversations ignore earlier opt-outs (STOP still ends that chat and is written to the TMS).

## Errors

Every error response is `{"error": {"code", "message"}}`, e.g. 401 `UNAUTHORIZED` (ops cookie missing or expired), 404 `NOT_FOUND` (unknown chat link), 409 `CONFLICT`, 422 `INVALID_INPUT`, 429 `DEMO_LIMIT` or `TOO_MANY_MESSAGES` (a chat takes at most 60 customer messages), 502 `TMS_REJECTED`, 503 `TMS_UNAVAILABLE` or `DEMO_UNAVAILABLE`.

- `GET /api/demo/info` → `{ops_passcode}` for the demo start page (built; `null` if `OPS_PASSWORD` is not set). The passcode is shown publicly on purpose (user's decision: sandbox data, judges have nobody to ask); it lives only in `OPS_PASSWORD` on the server.

## Privacy

- Phone numbers never reach the browser: the API returns only `phone_masked` (e.g. `98xxxxxx21`). The server stores a keyed hash (for opt-out across shipments) and the masked form, never the full number.
- TMS API keys are stored encrypted and never returned.

## Timeline event types

`NDR_RECEIVED`, `FIRST_MESSAGE_SENT`, `PROPOSAL_MADE`, `CONFIRMED`, `WRITE_SENT`, `WRITE_OK`, `WRITE_REJECTED`, `WRITE_UNKNOWN`, `WRITE_RECONCILED`, `REMINDER_SENT`, `HANDED_TO_OPS`, `TAKEOVER`, `HANDBACK`, `DESK_MESSAGE`, `OPTED_OUT`, `CLOSED`.

## Deployment

The frontend builds from `web/` with `npm run build` into `web/dist`. `vercel.json` (backend-owned) sends `/api/*` to FastAPI and every other path to `web/dist/index.html` (SPA fallback for `/`, `/chat/*`, `/console`).

## Jobs (built)
- `POST /api/jobs/run` with `Authorization: Bearer <JOB_SECRET>` or `Bearer <CRON_SECRET>` → `{reminded, opt_outs_retried, started}`, or `{skipped}` if a run is still going. 401 if the header matches neither (an unset secret matches nothing). Called by two timers: Vercel Schedules every 15 minutes (`vercel.json`, sends `CRON_SECRET`) and `.github/workflows/jobs.yml` (every 5 minutes on paper, `JOB_SECRET`); safe to call again at any time.
- Reminder: one per chat, when the agent spoke last and 2 hours passed (states contacted, collecting, confirming; all sources). Timeline event `REMINDER_SENT`.
- New chats: NDRs in the TMS feed whose failed attempt is under 24 hours old and that have no chat yet, as `source: "live"`.
