"""Re-attempt dates, computed by code in IST: today to 3 days ahead, no Sundays, no slot that has started."""
from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))  # India has no daylight saving
SLOTS = ("morning", "afternoon", "evening")
# Assumed slot start times (IST). Today's slot can be booked only before it starts. Change if Dellivery says otherwise.
SLOT_START_HOUR = {"morning": 9, "afternoon": 12, "evening": 16}
MAX_DAYS_AHEAD = 3
SUNDAY = 6


def now_ist() -> datetime:
    return datetime.now(IST)


def date_for(day_offset: int, now: datetime) -> date:
    return now.astimezone(IST).date() + timedelta(days=day_offset)


def problem(day: date, slot: str | None, now: datetime) -> str | None:
    """Why this day (and slot, if given) cannot be booked, or None if it can."""
    now = now.astimezone(IST)
    today = now.date()
    if not today <= day <= today + timedelta(days=MAX_DAYS_AHEAD):
        return "out_of_range"
    if day.weekday() == SUNDAY:
        return "sunday"
    if slot and day == today and now.hour >= SLOT_START_HOUR[slot]:
        return "slot_passed"
    return None


def open_slots(day: date, now: datetime) -> list[str]:
    return [s for s in SLOTS if problem(day, s, now) is None]


def open_days(now: datetime) -> list[date]:
    """Days a customer can still pick, for quick replies."""
    days = [date_for(i, now) for i in range(MAX_DAYS_AHEAD + 1)]
    return [d for d in days if open_slots(d, now)]
