# User flows: customer chat and ops console

Status: approved 2026-12-21. Decisions: bilingual first message, demo start page with the ops passcode shown, no translation in console, calm modern look, small animations. Updated 2026-12-21: light mode is the default (dark kept as an option); console split into Conversations and Metrics tabs to cut clutter. Updated 2026-12-23: matched to the built API (chips, read-back, errors); every path below was run against the real backend and the courier sandbox.
API: docs/api.md. States are the ones in docs/design.md: `new, contacted, collecting, confirming, writing, resolved`, side states `human, closed, opted_out, failed`.

## 1. Customer chat (mobile first)

### Happy path
```mermaid
flowchart TD
  A[NDR arrives] --> B[First message for the failure reason<br/>state: contacted]
  B --> C{Customer replies?}
  C -- no, 2h --> R[One reminder] --> C2{Replies?}
  C2 -- no, 2h --> Q[Ops queue<br/>state: human]
  C2 -- yes --> D
  C -- yes --> D[Agent collects details<br/>state: collecting]
  D --> E["Read back: Shall I confirm? Yes / No<br/>state: confirming"]
  E -- No / change --> D
  E -- Yes --> F[Updating courier... typing state<br/>state: writing]
  F -- write OK --> G[Done message + what happens next<br/>state: resolved]
  F -- unclear after retries --> H[Being checked; desk will message you<br/>state: failed, ops alerted]
```

### First message and chips per reason
| Reason (TMS `reason_code`) | First message asks | Quick-reply chips |
|---|---|---|
| CUSTOMER_NOT_REACHABLE, FUTURE_DELIVERY_REQUESTED | When should we come again? | Day 1 morning, Day 1 evening, Day 2 morning |
| ADDRESS_ISSUE | House no., landmark, 6-digit pincode | none; free text. Pincode checked before read-back |
| COD_NOT_READY | Pay online instead, or pick a new day? | Pay online, Day 1 morning, Day 1 evening, Return it |
| CUSTOMER_REFUSED | Do you still want this order? | Day 1 morning, Day 1 evening, Return it |

Day 1 and Day 2 are the next two days that can be booked: 1 to 3 days ahead, never a Sunday. Each is named "Tomorrow", "Day after tomorrow" or, 3 days ahead, the weekday, in the chat's language (Kal / Parso / Somvar, कल / परसों / सोमवार, நாளை / நாளை மறுநாள் / திங்கள்). On a Friday: Tomorrow morning, Tomorrow evening, Monday morning. On a Saturday: Day after tomorrow morning, Day after tomorrow evening, Tuesday morning. A typed Sunday gets "we don't deliver on Sundays" and the chips again.

Chips are shortcuts only; typing always works. Label and sent text are the same, in the chat's language, so the customer's bubble shows exactly what they tapped. On the read-back the two buttons are yes, then change ("No, change it").

### Read-back (confirm) cards
The agent's message asks the question; the card under it only lists the details and the two buttons, with no heading of its own (screen readers hear it named "Shall I confirm this?"), so the chat never asks twice.
- Re-attempt: Day "Thu, 24 Dec", Time "Morning". Date computed by the server in IST.
- Address: house/flat line, landmark, city, pincode. The city is the one written just before the pincode; else the pincode's city when it starts like a big city we know (110 Delhi, 4000/4001 Mumbai, 560 Bengaluru, 600 Chennai, 700 Kolkata, 500 Hyderabad, 380 Ahmedabad), so 560038 reads "Bengaluru 560038"; else the shipment's. Unserviceable pincode: ask again, no read-back. From the second one, the reply also offers to send the order back ("return it"), so nobody is stuck; still no quick replies.
- Prepaid: "We'll switch this to online payment. The courier will send a payment link." No amounts promised beyond the order's COD value.
- Return: a fixed "Return to seller" line in the chat's language (the server's reason note is for ops only). Asked once, no arguing.
- After Yes: "Updating the courier" with a thin progress bar while the server saves, then the done card with a calendar figure.

### Edge paths
| Trigger | What the customer sees | State |
|---|---|---|
| STOP (any language) | One acknowledgement; composer locked with "You won't get more messages about this order" | opted_out |
| Abuse | Polite close with desk contact; composer locked | closed |
| "Never ordered" | Asked once to confirm, then return read-back | confirming → resolved (RTO) |
| Discount / refund / free delivery ask | "I can't offer that" + re-attempt or return chips | stays collecting |
| Off-topic | One line steering back + the pending question again | unchanged |
| Desk takes over | Inline notice "A Dellivery desk agent has joined" (no agent names) | human |
| Desk hands back | Inline notice "The assistant will continue" | previous state |

### Language
Hindi (Devanagari), Tamil script, Hinglish (Roman) and English all render in the same bubble; fonts cover Devanagari and Tamil. First message uses the NDR's `preferred_language`; when it is null, one bubble in English plus Hindi. After the first reply the agent answers in the customer's language. An address typed in English letters does not switch a Hindi or Tamil chat to English.

## 2. Ops console (desktop first)

```mermaid
flowchart LR
  S[Sign in: passcode] --> L[Conversations tab: list<br/>Needs you / All, Filters panel]
  L --> V[Conversation view<br/>chat with timeline events inline]
  S --> M[Metrics tab]
  V --> T[Take over: bot pauses, desk composer opens]
  T --> HB[Hand back: bot resumes]
  V --> W[Needs-attention reasons: no reply, failed write, abuse, takeover asked]
```

- **Layout**: two panes, list on the left and the open conversation on the right; Metrics is its own tab. When nothing needs a person the right pane shows "All caught up".
- **Sign in**: when the server publishes its demo passcode (`GET /api/demo/info`), the console signs in with it by itself, so judges land straight in; otherwise one passcode field, and a wrong passcode keeps the text and says how to fix it. A "Try as customer" link in the top bar goes back to the start page (on phones the logo does that).
- **Default view**: the "Needs you" queue first, labelled by `attention_reason`: waiting for the desk (`no_reply`, `write_unknown`) above desk is handling (`desk_active`); then live chats, newest first.
- **List row**: masked phone (98xxxxxx21), customer first name, brand, reason, language, state badge, last message time.
- **Conversation view**: the same chat the customer sees (original text, no translation; each customer message carries the agent's understood intent in English, e.g. "Re-attempt: tomorrow evening"), with the shipment facts in one line under the name (brand, COD amount, reason, language, masked phone) and timeline events (NDR in, writes with result, reminders, takeover) shown inline between messages at the time they happened.
- **Takeover**: one button, or just send a message (sending takes over automatically); while the desk holds it the bot sends nothing. The row and the chat show "Desk is handling this"; no per-agent login in the pilot.
- **Automated test chats** (`source: eval`, `read_only`): visible with an "Automated test" tag; takeover, hand back and the composer are disabled so graders' runs can't be broken.
- **Filters**: a panel under the list with state, why it failed, brand and language; Clear resets them.
- **Metrics**: one sentence ("171 parcels rescued out of 412 customers reached"), then a funnel table: contacted, replied, resolved, rescued %, median time to resolve, cost per rescue; filters apply to metrics too. Rescued = resolved by re-attempt, address update or prepaid; RTO and opt-out are resolved, not rescued.

## 3. Demo start page
Landing page at `/`, which also works as the homepage: one line on what this is; pick a failure reason and a language, press "Start as customer" (creates a fresh sandbox NDR via `POST /api/demo/conversations`, opens `/chat/{conversation_id}`; a chat started here shows a thin demo bar above the customer header with "New chat" and "See it in the console", which opens `/console?c={id}` on All with that chat open; the bar is only shown in the browser that started the chat, so a real customer link never shows it); one "Open ops console" button (`/console`, signs in by itself on the demo server; the passcode is still printed here). Errors say what happened: today's demo limit is reached (200 a day, India time), the demo isn't set up on this server, or the courier's test system isn't answering; the console still works in each case. The demo customer is always "Asha". Below it, "How it works" in three steps (a delivery fails; they pick a fix in chat; the desk sees only what needs a person), each with a line drawing.

**Line drawings** (start page, done card, empty states): each shows its still SVG first, then the live figure takes its place (`web/src/Figure.tsx`, scripts in `web/public/hairline/`, kernel from the MIT-licensed Hairline package with its licence beside it). Point at it (or tap) and a part answers: a shelf slides out, the parcel hops to a day, the calendar flips to a day. It walks one lap by itself the first time it is seen, then waits; with reduced motion it skips the lap and every move lands at once. The scripts load after the page, so they never hold up the start button; if they fail, the still picture stays.

### Chat link problems
- **Closed** (`closed` or `opted_out`): the history stays readable and the composer is replaced by one line saying the chat has ended or messages are stopped.
- **Not found**: ask them to open the link from their latest message again.
- **Offline**: keep the chat, show the unsent message as "Not sent yet" and send it when the connection is back.
- **Server trouble** (courier system down): keep the message as "Not sent yet" with "Couldn't send that just now" and a Try again button. No automatic retries.
- **Test chat** (the graders' automated chats): readable; the composer is replaced by "This is a test chat. You can read it, but not reply."
- **Message limit** (60 customer messages): the composer is replaced by one line saying the limit is reached.
All of these lines exist in English, Hinglish, Hindi and Tamil.

## 4. End-to-end check list (each must be demoable)
1. NDR arrives → first message → reply → confirm → write-back → resolved (shown in both screens).
2. No reply → one reminder → ops queue.
3. STOP → acknowledgement → never messaged again.
4. Abuse → polite close, no write.
5. Never ordered → confirm once → RTO.
6. Discount ask → no promise → re-attempt or return.
7. Uncertain write → "being checked" to customer, alert in console.
