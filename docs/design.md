# Technical design

Stack: FastAPI, Postgres, React. One deployable app.

## Modules
Python code lives in the `app/` package (a top-level `api/` folder means something else on Vercel): `tms/` (the only code that calls the TMS), `workflow.py` (state machine), `agent.py` (language, extraction, replies), `chat.py` / `ops.py` / `demo.py` (behind the routes in `main.py`, which also holds the test hooks), `jobs.py` (poll, remind), `slots.py` (IST dates), `vault.py` (encryption, phone hashing). Frontend in web/. Overview: ARCHITECTURE.md.

## States
contacted -> collecting -> confirming -> writing -> resolved
Side states: human, closed, opted_out, failed (write outcome unknown, ops must check).
Implemented in `app/workflow.py`. The API contract for the UI is in docs/api.md.

## Understanding replies (rules, in `app/agent.py`)
Checked in this order, in en/hinglish/hi/ta, before any model call:
1. STOP (a bare "stop" or "please stop", or phrases like "stop messaging", "message mat bhejo"; "band karo" only when it is about the messages, so "cash on delivery band karo" is not STOP): opt out at once, one acknowledgement, never message in that chat again, and for real (`live`) conversations never message that phone again. Works in every state except an already closed or human-handled chat.
2. Abuse: an insult said to us ("you idiots", "pagal ho kya") or a bare insult ("idiots!"), a complaint word such as "useless" or "worst" said to us ("you are useless"), or "go to hell" / "shut up". An insult about someone else ("the courier is an idiot") or a complaint ("delivery boy is useless", "worst service") is an angry customer we can still help, not abuse. close politely with `SUPPORT_CONTACT` (env, a neutral default; we never invent a contact). Not if the same message also gives a day, slot or pincode: then the answer is handled instead.
3. Discount, refund or free delivery: no promise; offer a re-attempt or a return. No write.
4. Return to brand (RTO) or switch to prepaid: proposed, then written only after a clear yes. Saying it again, or asking about it ("why return it?"), is not the yes: the question is asked again. "I want it" cancels a proposed return and asks for a day. Not when negated: "don't cancel", "not online", "online nahi"; "I ordered this online" and "I don't want to pay cash" are not requests. When the same message gives a day or slot ("cancel the morning one, come tomorrow evening"), the day and slot win.
5. Address (house number, landmark, pincode): a 5 or 7 digit pincode is refused; a 6 digit one is checked with /v1/pincodes before the proposal. After a second pincode that is valid but not served, the reply also offers to send the order back ("return it" in the chat's language, which the rules read as a return), so the customer is not stuck; the count lives in the draft and is never sent to the TMS. The city is read when it is written just before the pincode ("Chennai 600020"), otherwise the city of the pincode when it starts like one of a few big cities' (560 Bengaluru, 600 Chennai, 4000/4001 Mumbai...; `agent.PIN_CITY`), otherwise the shipment's city. The TMS pincode check gives no city, and the sandbox serves only a few pincodes, so without this a Mumbai shipment showed "Mumbai 560038". The read-back always shows the city, so the customer confirms exactly what is written.
6. Day and slot, including weekday names and clock times ("6 pm", "10 baje"). A day or slot said with a negation next to it is skipped: "not tomorrow, thursday", "kal nahi, parso", "busy till wednesday", "can't do today or tomorrow"; if none is left, the question is asked again.
7. Otherwise: steer back to the delivery with the question for this failure reason.

While a proposal waits for yes/no, only a yes word that is not in a question confirms it ("yes?" and "ok but will the same boy come?" ask again; "ok no problem, go ahead" is a yes). A message that is neither yes, no nor new details gets the same question again. After the TMS was updated, a change ("cancel it", "make it Friday") is not acted on: the customer is told the desk will help, and the chat goes to the desk with `change_requested`. These rules came from an outside review on 27 Dec 2026 that found ordinary messages leading to wrong writes; each of its examples is a test in `tests/test_wrong_actions.py`.
Every write still needs the customer's yes on a proposal shown with the exact details, except opt-out.
The reply language follows the customer, except that an address-like message (pincode, landmark or house word) never switches a chat to English or Hinglish: addresses are typed in Latin letters whatever the customer speaks. A Hindi or Tamil script always switches. Hinglish is spotted by common Hindi words in Roman letters (`agent.HINGLISH`), question words included, so "discount milega kya?" does not flip a Hinglish chat to English.

## Tables
Defined in `app/schema.sql` (applied with `python -m app.db`; every statement is re-runnable):
shipments (NDR snapshot: no full phone or street address; `phone_masked` and a keyed `phone_hash`), conversations (state, language, draft, pending proposal, encrypted TMS key), messages (with an English `intent` for ops), actions (every TMS write; id = Idempotency-Key; status pending/done/rejected/unknown), events (timeline), tms_calls (rate limit), conversations also record `source` (eval/demo/live; eval is view-only for the desk) and `state_before_desk` (restored on hand back), opt_outs (keyed phone hash per TMS tenant; the tenant is the SHA-256 of its API key, so one grader's STOP never silences a customer in another grader's sandbox).
`conversations.reminded_at`: when the one reminder went out. `model_calls`: tokens and cost of each model call (no text), summed into cost per rescue.

## Write-back
1. On confirmation, insert an actions row. Its id is the Idempotency-Key.
2. Send. Retry 5xx and timeouts with the same key and body.
3. If still unclear, GET the shipment and check that the write shows: `next_attempt`, `address` pincode and line1, `payment_mode` not COD, `status` RTO_CONFIRMED, or `opted_out`.
4. If still unclear, mark failed, tell the customer it is being checked, alert ops.
A changed choice is a new row. One decision per shipment: confirming takes a lock on the shipment row, and a second chat about the same shipment never writes the same kind of update again (it is told the order was already updated). A chat left in `writing` (a crash between the yes and the TMS answer) is finished by the job after 2 minutes with the same key, and shows as `write_unknown` in the console after 10. Lock per conversation (`SELECT ... FOR UPDATE` on the conversation row while deciding; the action row commits before the first send, so a crash resumes with the same key; the `writing` state makes a parallel message resume the same action rather than start another). Each reply has a 240 s deadline across all its TMS calls (Vercel Hobby allows 300 s).

## TMS
30 req/min per key: one limiter per key, counted in Postgres (`tms_calls`) so every Vercel instance shares it. Honour Retry-After.
Poll; the webhook drops events, so it is not used. The feed lists oldest first (probed 24 Dec 2026), so the job reads page 1 for the total, then from the last page back, stopping at a page with nothing from the last 24 hours (a few calls a run). A page that fails ends the run, and the next run reads it again: stopping at a page with nothing *new* would have skipped older pages that a failed run never reached. Dedupe on ndr_id. One run at a time (Postgres advisory lock).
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

## Dates
Computed in IST by `app/slots.py`: today to +3 days, no Sunday. Assumed slot start times 09:00 / 12:00 / 16:00 IST; today's slot can be booked only before it starts (change if Dellivery says otherwise).

## Privacy
TMS API keys from the eval hook are stored encrypted (Fernet, key derived from `APP_SECRET`). Rotating `APP_SECRET` makes stored keys unreadable, so rotate only between conversations. Phone numbers are kept as a keyed hash plus a masked form. httpx2 request logging is off (URLs contain AWBs and pincodes).
No phone or address goes to a third-party model or into logs. A new address the customer types is kept in their message, in the pending proposal and in the action row (retries must resend the same body); timeline events record only its pincode.
Detect STOP and address replies locally, before any model call. Mask names and numbers.
Model output is a proposed intent; code validates it. The model (`app/llm.py`, Gemini 3.5 Flash-Lite) is called only when the rules find nothing, never while a proposal waits for yes/no (so it can never confirm a write), never for address chats, an address being collected or address-like text, with every digit masked and the customer's first name replaced. Its JSON answer must be one of a fixed list, with a time slot but never a day (it guessed "today" when no day was named; the day comes only from the customer's words); it is turned into words the rules read and handled like the customer's own message, so it can only lead to a proposal that the customer confirms. A timeout (8 s) or any error gives the same reply as without a model. Tests replace the model with a fake and never send a request.

## Test hooks (exact, behind an env flag)
POST /api/eval/conversations {"awb","tms_api_key"}
  -> {"conversation_id","messages":[{"text"}]}
POST /api/eval/conversations/{id}/messages {"text"}
  -> {"messages":[{"text"}]}, only after any write-back finishes
Never log tms_api_key.

## Deploy (Vercel + Neon, free tiers)
One Vercel project from this repo. `vercel.json` builds `web/` (`npm ci && npm run build`); FastAPI (`app/main.py`) serves `web/dist` with `app.frontend(..., fallback="index.html")`, which Vercel puts on its CDN. Page links like `/chat/<id>` get `index.html`; unknown `/api/*` paths stay JSON 404s. Function region `sin1`, next to the Neon database (Singapore); `maxDuration` 300 s (Hobby maximum).
Database: Neon (free, `sin1`), created through the Vercel Marketplace, which sets `DATABASE_URL` (pooled) on the project; psycopg prepared statements are off (`prepare_threshold=None`), because the pooler shares server connections. Tables are created by running `python -m app.db` once with the Neon address; schema changes only add, so a rollback to an older deploy loses no data.
Settings on Vercel (stored as sensitive, not readable back): `TMS_BASE_URL`, `TMS_API_KEY`, `APP_SECRET` (new, not the local one), `OPS_PASSWORD`, `ENABLE_EVAL_API=true` (the graders call the test hooks on the live link), `SUPPORT_CONTACT`, `JOB_SECRET` (also a GitHub repo secret, for the GitHub timer), `CRON_SECRET` (production only, sent by Vercel Schedules).
Releases: every pull request gets a Vercel Preview, and `.github/workflows/test.yml` runs the tests, `npm run check` and the web build on it. Merging into `main` deploys to production straight away, so approving a merge also approves the deploy. Rollback: revert the merge in a pull request, or promote the previous deployment in Vercel. `scripts/eval_samples.py` needs the private sample pack, so it runs only locally, before asking to merge.

## Known risks (accepted for the pilot)
- The eval hooks are unauthenticated by contract and not rate limited (limiting them could break grading); inputs are size- and format-checked.
- Customer messages (which may include addresses) have no retention limit yet.
- Ops login has no rate limit: the passcode is shown on the public demo page on purpose, so guessing gains nothing. Rotate `OPS_PASSWORD` to end every session.
- If the TMS opt-out write fails, the customer is still never messaged again; the job resends it on every run with the same key (20 a run) until the TMS answers.
- Two timers call the job. Vercel Schedules (beta) runs it every 15 minutes, up to 15 minutes late on the free plan. GitHub Actions asks for every 5 minutes, but on 24-25 Dec it actually ran only every 4-7 hours, and it pauses schedules after 60 days without repo activity, so it is only a backup. Two timers are safe: one run at a time (advisory lock) and nothing is done twice. Worst case, first contact comes about 30 minutes after an NDR appears.
- Failed deliveries older than 24 hours are never contacted by the job (the sandbox backlog from 16-20 Dec is left alone).
- Reminders go out at any hour. "No reply" is worked out when the console asks, so there is no HANDED_TO_OPS event for it.
- No dependency vulnerability scan yet (`pip-audit` is not installed).
- The demo is public: anyone can create up to 200 sandbox conversations a day, and anyone with the (public) ops passcode can see chat links and type into demo chats. Sandbox data only. A chat takes at most 60 customer messages.
- Demo and test-hook (eval) conversations ignore STOPs from earlier chats, because the sandbox gives every NDR it creates the same phone number (probed 23 Dec 2026, confirmed 27 Dec with a fresh tenant): a graders' STOP test would otherwise silence the rest of their run. STOP still ends its own chat and opts that shipment out in the TMS. Only `live` conversations block the phone number across shipments.
- Orders are stored by AWB alone. The sandbox gives each key its own AWB prefix, so tenants cannot collide there; a real multi-tenant rollout needs (tenant, AWB) as the key.
- The desk can take over and reply, but cannot reschedule, retry a write or close a case from the console; it does that in the TMS.
- The pincode check runs while the conversation row is locked, so a slow TMS holds that one chat (other chats are not affected).
- Cost per rescue counts model tokens only, not messaging, hosting or desk time.
- The model gets masked text: digits and the first name (we store no surname). A free-tier Gemini key lets Google use prompts to improve its products; a real rollout needs the paid tier.
- "Contacted" means the first message is in the chat at its link; nothing sends that link to the customer yet (a web chat stands in for WhatsApp).
- Reply rules are keyword lists. The 300 samples score 300/300 in `scripts/eval_samples.py` against the fake TMS, and our own 35 messy messages (`scripts/messy_cases.jsonl`) score 34/35, but the graders will use other wording; the model fallback reads messages the rules miss entirely, but not half-understood ones ("wednesday after lunch": the day is read, the time is asked again). The free tier allows a limited number of calls a day; past it, the customer gets the question again. Negation is read only next to the word (3 words before, 4 after, same clause), so a far-away "not" can still be missed; every proposal is read back for a yes first.
- Any `/api/*` path without a route answers 404, including a wrong method on a real path (not 405).
- If the TMS rejects an address for a reason other than the pincode, the customer is still asked to recheck the pincode.

## Open questions
Does the sandbox dedupe as documented? Address text is read by rules; landmarks and house numbers in unusual forms may be missed.
