# Dellivery NDR Rescue

When a cash-on-delivery parcel can't be delivered, the courier files an NDR (non-delivery report), and most of these parcels go back to the brand (RTO). This app messages the customer in a WhatsApp-style web chat, in English, Hindi, Hinglish or Tamil. It agrees a fix with them: a new delivery day and slot, a corrected address, paying online, or a confirmed return. Only after the customer says yes does it write the outcome back to the courier's TMS. An ops console shows every chat, lets a person take over, and tracks how many shipments were rescued.

**Live:** https://dellivery-ndr.vercel.app (runs against the TMS sandbox; sandbox data only)

## Try it

1. Open the live link. Pick a failure reason and a language, then start a chat. This creates a fresh NDR in our sandbox and opens the customer's chat.
2. Reply as the customer, by tapping a button or typing ("kal shaam", "600020 ke paas", "STOP").
3. Open **Console**. No login needed: it signs in with the public demo passcode, which is also shown on the start page. You'll see the chat, its timeline, and the metrics. You can take over and hand back.

## What it handles

| Case | Outcome |
|---|---|
| Not reachable / future delivery | Day (today to +3, no Sunday, IST) and slot confirmed, then one re-attempt written |
| Address issue | House no., landmark and a serviceable 6-digit pincode confirmed, then the address written. After two pincodes we can't serve, a return is offered too |
| COD not ready | Pay online (the TMS sends the link) or a new slot |
| Refused / never ordered | Confirmed once, then return (RTO). No arguing |
| No reply | One reminder after 2 hours, then the ops queue |
| STOP | Opt-out written at once, one acknowledgement, never messaged again |
| Abuse | Polite close with the support contact, no write |
| Off-topic / discount or refund requests | Steered back to the delivery; no promises |

Nothing is written without the customer's yes to the exact details shown, except an opt-out. A question, or repeating the request, is never taken as the yes. Every write carries a stored Idempotency-Key. If the TMS loses the response to a write, the app checks the shipment before trying again (see [ARCHITECTURE.md](ARCHITECTURE.md)).

## Test hooks (for graders)

Enabled on the live link (`ENABLE_EVAL_API=true`), and 404 when the flag is off:

```
POST /api/eval/conversations                 {"awb", "tms_api_key"} -> {"conversation_id", "messages": [{"text"}]}
POST /api/eval/conversations/{id}/messages   {"text"}               -> {"messages": [{"text"}]}
```

The second call returns only after any TMS write-back has finished. The full API is in [docs/api.md](docs/api.md).

## Run it locally

You need Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 24, and Docker.

```bash
docker run -d --name ndr-pg -e POSTGRES_PASSWORD=dev -p 5440:5432 postgres:18-alpine
cp .env.example .env        # then fill it in (below)
uv sync
uv run --env-file .env python -m app.db                          # create the tables
uv run --env-file .env uvicorn app.main:app --port 8000          # API on :8000
cd web && npm ci && npm run dev                                  # website; /api goes to :8000
```

`.env` settings:

- `DATABASE_URL=postgresql://postgres:dev@127.0.0.1:5440/postgres`
- `TMS_BASE_URL`: the TMS sandbox address.
- `TMS_API_KEY`: a sandbox key, from `POST /v1/sandbox/tenants {"name"}`. It's used by the demo button and the timer job.
- `APP_SECRET`: any long random string. It encrypts stored TMS keys.
- `OPS_PASSWORD`: the console passcode.
- `ENABLE_EVAL_API=true` to turn on the test hooks.
- `SUPPORT_CONTACT` (optional).
- `LLM_API_KEY` (optional): a Gemini API key for the model fallback.
- `JOB_SECRET` / `CRON_SECRET`: passwords for `POST /api/jobs/run` (GitHub Actions and Vercel Schedules).

`cd web && npm run dev:mock` runs the website alone, with a built-in fake API.

## Tests

```bash
uv run --env-file .env pytest -q        # 389 tests; needs the local Postgres above (never a remote one)
cd web && npm run check && npm run build
```

- **CI:** `.github/workflows/test.yml` runs all of the above on every pull request and on `main`. It builds the website first and fails if any test is skipped.
- **What the tests use:** a fake TMS that times out, returns 500s and 429s, and loses responses to writes that succeeded.
- **Sample eval:** `scripts/eval_samples.py` replays the 300 labelled pilot conversations against the fake TMS and scores 300/300. That file is private, so this check runs only locally, before each merge.
- **Messy cases:** `scripts/messy_cases.jsonl` holds 35 awkward messages of our own (typos, "not tomorrow, thursday", "don't cancel", addresses with a preamble). Run `uv run --env-file .env python -m scripts.eval_samples scripts/messy_cases.jsonl`: 34/35. The miss ("after lunch") gets the question asked again, not a wrong write.

## Status

- **Built and live:**
  - all the flows above, in four languages;
  - the test hooks;
  - the ops console: filters, chat, timeline, takeover, metrics;
  - the reminder / new-NDR job, run every 15 minutes by Vercel Schedules, with GitHub Actions as a backup;
  - **model fallback** (Gemini 3.5 Flash-Lite, on when `LLM_API_KEY` is set): only for a message the rules can't read.
    - Numbers and the customer's name are masked first. STOP, abuse, addresses and yes/no answers to a proposal never reach it, so it can never confirm a write.
    - Its answer must be one of a fixed list, and it is handled like the customer's own words, so every write still needs their yes.
    - If it is slow (over 8 s) or fails, the customer gets the question again, as without it.
  - **cost per rescue:** model tokens are recorded and priced at the paid-tier list price ($0.30 / $2.50 per 1M tokens in / out, ₹90 per $). We run on the free tier, which charges nothing. Over the 300 sample chats the rules read all but 4 messages: 4 calls, about ₹0.05 in all.
- **Fixed after an outside review (27 Dec):** ordinary messages that led to wrong writes ("why return it? I want it" wrote a return; "cash on delivery band karo" opted out), double bookings from two chats on one shipment, writes cut off by a crash, and NDRs the job could skip after a failed page. Each example is a test in `tests/test_wrong_actions.py`.
- **Known risks and limits:** see [docs/design.md](docs/design.md#known-risks-accepted-for-the-pilot).

## AI usage log

- **Building it:** I used Claude Code (Anthropic's coding agent) in two sessions: one for the backend, tests and docs, one for the web UI. I set the requirements and made the product decisions, for example: offer a return after two bad pincodes, contact only NDRs from the last 24 hours, let test chats ignore earlier STOPs. Claude proposed plans, wrote the code and tests, and ran the checks. Every change went through a pull request with CI, and I approved each push and merge.
- **Inside the product:** Gemini 3.5 Flash-Lite, only as a fallback for messages the rules can't read. It gets masked text, picks from a fixed list of answers, and never writes to the TMS.
- **Not AI:** dates, slot rules, TMS writes and the safety rules (STOP, no promises) are plain code, covered by 389 tests.

## Docs

- [ARCHITECTURE.md](ARCHITECTURE.md): how it fits together.
- [docs/discovery.md](docs/discovery.md): users, today's process, success metrics, scope and risks.
- [docs/PRD.md](docs/PRD.md): what it must do.
- [docs/design.md](docs/design.md): the detailed design and risks.
- [docs/api.md](docs/api.md): the API contract.
- [docs/ux/flows.md](docs/ux/flows.md): the screens.
- [docs/plan.md](docs/plan.md): the build plan.

## Third-party notices

- The moving line figures use the Hairline kernel (MIT, © 2026 Lucas Marques). Its licence is at [web/public/hairline/LICENSE.txt](web/public/hairline/LICENSE.txt).
