"""Fallback for messages the rules can't read. Gemini picks from a fixed list and code checks the answer; the answer
is then handled like the customer's own words, so every write still needs their yes. Only masked text is sent:
no digits, no customer name. STOP, abuse and addresses are handled before this and never reach it."""
import json
import os
import re

import httpx2

MODEL = "gemini-3.5-flash-lite"
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
TIMEOUT_S = 8  # slower than this, the customer gets the question again, as without a model
# Paid-tier list price per token (Dec 2026). The free tier we run on charges nothing; this is what scale would cost.
USD_IN, USD_OUT = 0.30 / 1e6, 2.50 / 1e6
INR_PER_USD = 90  # ponytail: fixed rate, fine for a cost estimate

CHOICES = ["reattempt", "return", "pay_online", "yes", "no", "discount", "unclear"]
DAYS = ["today", "tomorrow", "day_after", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "none"]
SLOTS = ["morning", "afternoon", "evening", "none"]
WEEKDAYS = DAYS[3:10]
# What each answer means, in words the rules already understand.
AS_WORDS = {"return": "return it", "pay_online": "pay online", "yes": "yes", "no": "no", "discount": "discount"}

_post = httpx2.post  # tests replace this


def enabled() -> bool:
    return bool(os.environ.get("LLM_API_KEY"))


def mask(text: str, name: str | None) -> str:
    text = re.sub(r"\d", "#", text)  # phone numbers, house numbers, pincodes, in any script
    for word in (name or "").split():
        text = re.sub(rf"(?i)\b{re.escape(word)}\b", "[name]", text)
    return text


def _prompt(text: str, reason: str, asking: str, weekday: int) -> str:
    return f"""You read one chat message from an Indian customer whose cash-on-delivery parcel was not delivered ({reason}).
We last asked them for: {asking}. Today is {WEEKDAYS[weekday].title()}. The message may be English, Hinglish, Hindi or Tamil.
Pick what they want:
- reattempt: deliver it again. Give the day and slot if they said one (morning 9-12, afternoon 12-4, evening 4-8), else "none".
- return: send the order back, they don't want it.
- pay_online: pay online instead of cash.
- yes / no: a plain answer to what we asked.
- discount: they ask for a discount, refund or something free.
- unclear: anything else.
Message: <<<{text}>>>"""


def understand(text: str, *, reason: str, asking: str, name: str | None, weekday: int) -> tuple[dict | None, dict | None]:
    """(answer, usage). The answer is None when the call fails or the reply is not one of the listed values."""
    schema = {"type": "object", "required": ["choice", "day", "slot"], "properties": {
        "choice": {"type": "string", "enum": CHOICES}, "day": {"type": "string", "enum": DAYS},
        "slot": {"type": "string", "enum": SLOTS}}}
    body = {"contents": [{"role": "user", "parts": [{"text": _prompt(mask(text, name), reason, asking, weekday)}]}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": 60, "responseMimeType": "application/json",
                                 "responseJsonSchema": schema, "thinkingConfig": {"thinkingLevel": "minimal"}}}
    try:
        r = _post(URL, headers={"x-goog-api-key": os.environ["LLM_API_KEY"]}, json=body, timeout=TIMEOUT_S)
        data = r.json() if r.status_code == 200 else {}
    except (httpx2.HTTPError, ValueError):
        return None, None
    meta = data.get("usageMetadata") or {}
    tokens_in = meta.get("promptTokenCount", 0)
    tokens_out = meta.get("candidatesTokenCount", 0) + meta.get("thoughtsTokenCount", 0)
    usage = {"tokens_in": tokens_in, "tokens_out": tokens_out,
             "cost_inr": (tokens_in * USD_IN + tokens_out * USD_OUT) * INR_PER_USD} if meta else None
    try:
        answer = json.loads(data["candidates"][0]["content"]["parts"][0]["text"])
    except (KeyError, IndexError, TypeError, ValueError):
        return None, usage
    ok = (isinstance(answer, dict) and answer.get("choice") in CHOICES and answer.get("day") in DAYS
          and answer.get("slot") in SLOTS)
    return (answer if ok else None), usage


def as_words(answer: dict) -> str | None:
    """The answer as words the rules read ("wednesday afternoon", "return it"), or None when there is nothing to act on."""
    if answer["choice"] == "reattempt":
        day = {"none": "", "day_after": "day after tomorrow"}.get(answer["day"], answer["day"])
        slot = "" if answer["slot"] == "none" else answer["slot"]
        return f"{day} {slot}".strip() or None
    return AS_WORDS.get(answer["choice"])
