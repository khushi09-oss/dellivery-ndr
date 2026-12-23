# What the UI needs from the API

The contract lives in `docs/api.md` (backend-owned). The UI mocks to it in `web/src/mocks/` until endpoints exist.
This file lists only open requests from the UI, with the screen and the reason.

## Open
None.

## Settled 2026-12-21 (backend answers on chat)
- Quick replies: `value` equals `label`, both in the chat's language; the UI sends `value` and the bubble shows the stored text as is.
- When `state` is `confirming`, `quick_replies[0]` is yes and `[1]` is change (pinned by a backend test).
- `pending.rto.reason` is an internal note for the courier, ops-only; the chat card shows a fixed "Return to seller" line in the chat's language.

## Settled 2026-12-21 (now in docs/api.md)
- Ops detail has `customer_first_name`, `phone_masked`, `attention_reason`.
- `attention_reason: no_reply | write_unknown | desk_active | null`.
- A desk message takes over automatically.
- Errors: `{"error": {"code", "message"}}` with 401, 404, 409, 422, 429 DEMO_LIMIT, 503.
- List: needs_attention first, then newest; max 200, no paging.
- "Rescued" definition accepted by the user.
- Start page reads the passcode from `GET /api/demo/info -> {ops_passcode}`.
- `source: eval | demo | live` and `read_only`; eval chats are view-only (409 on takeover, hand back, desk send).
