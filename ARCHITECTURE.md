# Architecture

The whole app is one deployable unit: a FastAPI app on Vercel that also serves the React website, plus one Postgres database (Neon). It sits between customers and the courier's TMS. Customers are reached through a web chat (WhatsApp is out of scope for the pilot), and outcomes are written to the TMS through its API. Details and the decisions behind them are in [docs/design.md](docs/design.md).

## The pieces

Solid lines are built and live. The dashed box isn't built yet.

```mermaid
flowchart LR
  customer([Customer<br/>web chat]) --> api
  ops([Ops desk<br/>console]) --> api
  grader([Graders<br/>test hooks]) --> api
  timers([Vercel Schedules every 15 min<br/>GitHub Actions backup]) -->|POST /api/jobs/run| api

  subgraph vercel [Vercel function, region sin1]
    api[app/main.py<br/>routes] --> chat[chat.py / ops.py / demo.py]
    api --> jobs[jobs.py<br/>new NDRs, reminder,<br/>opt-out retries]
    chat --> workflow[workflow.py<br/>state machine, locks,<br/>write-back]
    jobs --> workflow
    workflow --> agent[agent.py<br/>rules in 4 languages]
    workflow --> slots[slots.py<br/>IST dates]
    workflow --> tms[app/tms/<br/>client + rate limiter]
    workflow -.-> llm[llm.py<br/>Gemini fallback,<br/>masked text only]
  end

  workflow --> db[(Postgres / Neon)]
  tms --> db
  tms --> courier[(Courier TMS)]
```

| Part | Job |
|---|---|
| `app/main.py` | The HTTP routes: chat, ops, demo, the test hooks and the job. It also serves `web/dist`. |
| `app/workflow.py` | One conversation's state: `contacted → collecting → confirming → writing → resolved`, plus `human`, `closed`, `opted_out` and `failed`. It decides what to propose, when to write, and what to say. |
| `app/agent.py` | Understands a reply with rules, checked in this order: STOP, abuse, discount request, return/prepaid, address, day and slot, otherwise steer back. It also writes every message and button in the chat's language. |
| `app/slots.py` | Bookable days and slots in IST: today to +3 days, no Sunday. Code computes dates; nothing else does. |
| `app/tms/` | The only code that calls the TMS: retries, Retry-After, and a 30-requests-a-minute limit per key, counted in Postgres so every instance shares it. |
| `app/jobs.py` | Run by the timers. It starts chats for NDRs under 24 hours old, sends the one reminder, and resends unconfirmed opt-outs. Only one run happens at a time (a Postgres advisory lock). |
| `app/vault.py` | Encrypts stored TMS keys, hashes and masks phone numbers, and signs ops sessions. |
| `web/` | React: the start page, the customer chat (`/chat/<id>`) and the ops console (`/console`). It checks for updates every 3 s; there are no websockets on serverless. |

## One customer message, end to end

1. `POST /api/chat/{id}/messages` → `workflow.handle`, which locks the conversation row (`SELECT … FOR UPDATE`).
2. `agent` reads the text: language, intent, day/slot or address. The result is only a *proposal*: code checks it against `slots` and, for an address, against the TMS pincode check.
3. The customer sees the exact details and confirms with yes.
4. **Write-back:**
   1. An `actions` row is saved first. Its id is the Idempotency-Key.
   2. The TMS call is sent, and 5xx errors and timeouts are retried with the same key and body.
   3. If the answer is still lost, the app reads the shipment to see whether the write landed.
   4. If it still can't tell, the chat is marked `failed`, the customer is told it's being checked, and the chat goes to the top of the console's "Needs you" queue.
5. The reply, buttons and timeline event are saved, and the response returns only after the write-back has finished. That's what the test hook contract requires.

## Data

All tables are in `app/schema.sql`, and every statement can be run again safely:

| Table | Holds |
|---|---|
| `shipments` | An NDR snapshot, with no full phone or street address |
| `conversations` | State, language, draft, pending proposal, encrypted TMS key |
| `messages` | Each chat message, with an English intent shown to ops |
| `actions` | One row per TMS write (the Idempotency-Key) |
| `events` | The timeline |
| `tms_calls` | Rate-limit counts |
| `opt_outs` | A keyed phone hash per TMS tenant |

Schema changes only add things, so rolling back to an older deploy loses no data.

## Choices and their trade-offs

| Choice | Why | Cost |
|---|---|---|
| Rules first, model only as a fallback | Free, fast and predictable. STOP and addresses never leave the server | Half-understood messages (a day but an unknown time) still get the question again |
| Poll the TMS feed, no webhook | The webhook drops events | First contact can take up to ~30 min on the free timer |
| Rate limiter and locks in Postgres | Serverless instances share no memory | One extra small query per TMS call |
| Check the shipment after a lost write | The TMS sometimes loses the response to a write that succeeded | One extra read when that happens |
| One Vercel function plus Neon, free tiers | No domain or servers to look after until the end of January | Schedules every 15 min at best; 300 s per request |

## Model fallback (`app/llm.py`)

- Called only when the rules find nothing in a message, at most once per message. Never for STOP, abuse, addresses (address chats, an address being collected, address-like text), and never while a proposal waits for yes/no: only the customer's own words confirm a write.
- Sends the message with every digit turned into `#` and the customer's first name replaced, plus the NDR reason and what we last asked.
- The reply must be JSON from a fixed list (reattempt with a time slot, return, pay online, yes, no, discount, unclear). The model never picks the day: given the chance it guessed "today" when the customer named none, so the day only ever comes from the customer's words and is otherwise asked for. The answer is turned into words the rules read ("evening", "return it") and handled like the customer's own words, so it can only lead to a proposal that needs a yes.
- Tokens per call go to `model_calls` (no text), which the console's cost per rescue sums.
