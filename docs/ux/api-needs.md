# What the UI needs from the API

The contract lives in `docs/api.md` (backend-owned). The UI mocks to it in `web/src/mocks/` until endpoints exist.
This file lists only open requests from the UI, with the screen and the reason.

## Open
1. **Quick replies: what the customer's bubble shows.** Chat screen. The UI sends a chip's `value` as `{text}` (as `docs/api.md` says). The bubble should show the chip's `label` in the customer's language (e.g. "Kal shaam"), not the value ("tomorrow evening"). Ask: store and return the label for that message, or tell the UI to send the label instead. The mock stores the label.
2. **Confirm buttons come from `quick_replies`.** Chat screen. When `state` is `confirming`, the UI draws the read-back card from `pending` and uses the first two `quick_replies` as its buttons (yes first, change second). Ask: confirm that order, or add a flag.
3. **`pending.rto.reason` language.** Chat screen. The read-back card shows `reason` as is. Ask: send it in the chat's language, or the UI shows a fixed "Return to seller" line instead.

## Settled 2026-12-21 (now in docs/api.md)
- Ops detail has `customer_first_name`, `phone_masked`, `attention_reason`.
- `attention_reason: no_reply | write_unknown | desk_active | null`.
- A desk message takes over automatically.
- Errors: `{"error": {"code", "message"}}` with 401, 404, 409, 422, 429 DEMO_LIMIT, 503.
- List: needs_attention first, then newest; max 200, no paging.
- "Rescued" definition accepted by the user.
- Start page reads the passcode from `GET /api/demo/info -> {ops_passcode}`.
- `source: eval | demo | live` and `read_only`; eval chats are view-only (409 on takeover, hand back, desk send).
