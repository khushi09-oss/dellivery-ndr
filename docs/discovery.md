# Discovery note

From the client brief, the kick-off call, the TMS sandbox docs, my own probes of the sandbox and the 2,000 sample NDRs.

## Users and what each wants

- **Customer** whose COD parcel failed. Wants the parcel with the least effort, in their own language. From the kick-off: north India often writes Hinglish (Roman letters), Tamil Nadu writes Tamil, older customers in UP and Bihar write Hindi script. Some are angry. Some say "I never ordered this".
- **NDR desk** (40 people in Gurugram, led by Fatima). Today they call from a spreadsheet. They want to see every chat, jump in when needed, and get the no-reply cases after one reminder. No spamming.
- **Ritu, Head of Last-Mile Ops.** Wants fewer returns, one screen showing how many we rescued, and the cost per rescued shipment. Above ₹10 she needs a story for finance.
- **Brands** (2,000 D2C). Each return costs them ₹150–200 and some are leaving over return rates. Nobody may promise refunds, discounts or free delivery for them: last year a 10%-off promise was billed back.
- **TMS team (Karan).** Don't break the sandbox, stay under 30 calls a minute, and never double-book a re-attempt: couriers get penalised.
- **Legal.** No phone numbers or addresses in third-party AI logs. STOP means never message that person again.

## Today's process and where it breaks

About 18% of COD orders fail on the first try. The TMS creates an NDR, the desk calls from a spreadsheet, and if they reach someone, they type the fix into the TMS by hand.

- **Reach:** only about 35% are reached, often after the courier has already marked the parcel for return. Too late.
- **Speed:** hours, not minutes.
- **Language:** the caller may not speak the customer's language.
- **Typing by hand:** mistakes, and a retried update once double-booked a courier (last quarter).
- **No record** of what was promised.

In the 2,000 sample NDRs: not reachable 757 (38%), address issue 462 (23%), future delivery requested 270, refused 266, COD not ready 245. So the biggest problems are "couldn't reach" and "wrong address", and Fatima says the pincode is often the wrong part.

## Success metrics (baseline, target, how measured; 5-day vs 4-week)

| Metric | Baseline | 4-week target | How I measure it |
|---|---|---|---|
| RTO rate, pilot brands | 31% | under 24% | TMS outcomes, pilot brands vs similar non-pilot brands |
| Re-attempt success | not known | over 70% | re-attempts we booked that end up delivered |
| Median time to resolve | hours today | under 2 h | first message to the confirmed TMS write (console) |
| First contact | often too late | within 30 min | NDR time to our first message |
| Cost per rescue | – | under ₹10 | model spend ÷ rescued (console) |

- **In 5 days** I can measure what the agent does: contacted, replied, resolved, rescued %, time to resolve and cost per rescue, all in the console. And accuracy: 300/300 on the sample chats, 34/35 on 35 messy messages I wrote myself. The AI costs about ₹0.01 per call at the paid price, and only 4 messages in the 300 sample chats needed it.
- **Only 4 weeks** can show whether booked re-attempts actually get delivered and whether the return rate drops.
- **"Rescued"** means the parcel keeps going to the customer (new slot, new address or prepaid), counted only after the TMS confirms the write. A return is resolved, not rescued.
- **Week 1 of a real rollout**, I'd watch: reply rate by language and reason; wrong outcomes (desk spot-checks 50 chats a day); takeovers per 100 chats; writes that ended unclear or rejected; opt-outs; delivered rate of booked re-attempts; cost per rescue.

## Scope and why

- **WhatsApp-style web chat** in English, Hinglish, Hindi and Tamil script. Real WhatsApp needs business approval; the web chat proves the same flow.
- **All 5 NDR reasons**, each with its fix: new slot, corrected address (pincode checked with the TMS first, plus a landmark), switch to prepaid, or a confirmed return. Plus STOP, abuse, off-topic and discount requests.
- **Every fix is read back** and needs the customer's yes before anything is written.
- **Safe TMS writes:** retries with backoff, a shared rate limit, pagination, an Idempotency-Key saved before each write, and a shipment check when the TMS loses the answer.
- **One reminder**, then the chat goes to the desk.
- **Ops console:** filters, chat, timeline per shipment, takeover and hand back, metrics.
- **Rules first** (free, fast, testable, data stays with us), with Gemini only for what the rules miss.
- **Only NDRs from the last 24 hours** are contacted automatically: the 30-minute promise is about new failures, not an old backlog.

## Non-scope and why

- **Real WhatsApp, SMS or voice calls:** approvals and cost. The flow first.
- **Per-brand settings** (tone, allowed actions, languages): one rule set is enough to prove the pilot.
- **Refunds, discounts, free delivery:** not ours to promise.
- **Quiet hours:** the client hasn't decided, so reminders can go out at any hour.
- **Deleting old chats:** fine for a pilot, needed before a real rollout.
- **A "talk to a person" button:** someone stuck on a pincode we don't serve is offered a return instead.

## Risks and mitigations

| Risk | What I did |
|---|---|
| TMS slow, 500s, lost answers | Retry with the same Idempotency-Key; check the shipment if the answer is lost; still unclear → the desk |
| Double-booked re-attempt | One key per confirmed action, saved before sending; one decision at a time per chat |
| 30 calls a minute | A shared counter in the database; wait when the TMS says 429 |
| Webhook drops events | Poll the feed instead |
| Wrong date or slot | Dates worked out by code in India time (today to +3, no Sundays); every booking read back; the AI never picks a day |
| Customer data in AI logs | STOP and addresses handled on our server; only masked text (no numbers, no name) goes to the AI, never an address |
| False promises | Fixed replies; a discount ask gets "no promise" |
| Abuse | Polite close with the support contact |
| STOP missed | Checked first, in every language; sent to the TMS and retried until it's confirmed |
| Wording the rules don't know | AI fallback; if that fails, ask again, never guess |
| Free hosting limits | First contact can take up to ~30 min |

**Assumptions I made:** slots start at 9:00, 12:00 and 16:00 IST; the reminder goes after 2 h, and the chat goes to the desk 2 h after that; STOP blocks that phone number across shipments.
