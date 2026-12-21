# PRD: Dellivery NDR Rescue (5-day pilot)

## Problem
COD deliveries that fail first time often end in RTO (INR 150-200 each). The NDR desk calls by hand and reaches about 35% of customers.

## Users
- Customer: fix the delivery quickly, in their language.
- NDR desk: see every conversation, take over when needed.
- Ops head: see shipments rescued and cost per rescue.
- Brand: fewer returns, no unauthorised promises.

## Flows and acceptance criteria
| Case | Done when |
|---|---|
| Not reachable / future delivery | Valid date and slot confirmed, one re-attempt written |
| Address issue | House no., landmark, serviceable 6-digit pincode confirmed, address written |
| COD not ready | Customer chooses prepaid (TMS sends link) or new slot |
| Refused / never ordered | Confirmed once, then RTO. No arguing |
| No reply | One reminder, then ops queue |
| STOP | Opt-out written, one acknowledgement, never messaged again |
| Abuse | Polite close with ops contact, no write |
| Off-topic | Steered back to the delivery |
| Discount / refund request | No promise; offer re-attempt or return |

Re-attempts: today to +3 days (IST), no Sunday; morning, afternoon, evening.
Languages: English, Hindi, Hinglish, Tamil.

## Ops console
Filtered list, chat, timeline, takeover, metrics (contacted, resolved, rescued %, time to resolve), cost per rescue.

## 4-week targets
RTO 31% to below 24%; re-attempt success above 70%; median resolution under 2 hours.
First contact within 30 minutes of a new failed attempt.

## Out of scope for the core
Voice calls, per-brand config, real WhatsApp.

## Assumptions (change if Dellivery says otherwise)
- Reminder after 2 hours, ops handover 2 hours later (configurable).
- STOP blocks the phone number across all shipments.
- 30-minute target applies to new events, not backlog.
- Quiet hours are undecided.
