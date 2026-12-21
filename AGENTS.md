# Context for coding agents

Project: AI agent that rescues failed COD deliveries over a web chat.
Read docs/PRD.md and docs/design.md before changing code.

## Rules
- All TMS calls go through app/tms/. Never call it directly elsewhere.
- No write without customer confirmation (opt-out is immediate).
- Every write has a stored Idempotency-Key, reused on retry.
- The model never calls write endpoints; workflow code does.
- No phone, address or API key in logs or model prompts.
- Never promise refunds, discounts or free delivery.
- Dates are computed in IST by code, not by the model.
- Keep the eval endpoint contract exactly as written.

## How to work
- One task from docs/plan.md at a time. Plan first, then code.
- Write a failing test for each rule or bug.
- Ask when a requirement is unclear. Do not invent TMS fields.
- Do not add dependencies or features without saying why.
- A task is done when tests pass and docs match.
