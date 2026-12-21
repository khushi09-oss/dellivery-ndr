from datetime import date, datetime, timedelta, timezone

import pytest

from app.slots import IST, date_for, open_days, problem

MON_10AM = datetime(2026, 12, 21, 10, 0, tzinfo=IST)  # Monday
SAT_6PM = datetime(2026, 12, 26, 18, 0, tzinfo=IST)  # Saturday evening


def test_day_offsets_count_from_today_in_ist():
    assert date_for(1, MON_10AM) == date(2026, 12, 22)


def test_ist_date_is_used_not_utc():
    utc_evening = datetime(2026, 12, 21, 19, 0, tzinfo=timezone.utc)  # already 22 Dec 00:30 in India
    assert date_for(0, utc_evening) == date(2026, 12, 22)


@pytest.mark.parametrize("day, slot, now, want", [
    (date(2026, 12, 22), "evening", MON_10AM, None),
    (date(2026, 12, 24), "morning", MON_10AM, None),                 # +3 days is the last allowed
    (date(2026, 12, 25), "morning", MON_10AM, "out_of_range"),       # +4
    (date(2026, 12, 20), "morning", MON_10AM, "out_of_range"),       # yesterday
    (date(2026, 12, 27), "morning", SAT_6PM, "sunday"),
    (date(2026, 12, 21), "morning", MON_10AM, "slot_passed"),        # morning starts 9:00
    (date(2026, 12, 21), "afternoon", MON_10AM, None),               # afternoon starts 12:00
    (date(2026, 12, 21), "evening", MON_10AM + timedelta(hours=6), "slot_passed"),  # 16:00
    (date(2026, 12, 27), None, SAT_6PM, "sunday"),                   # day alone can already be refused
])
def test_problem_with_a_requested_slot(day, slot, now, want):
    assert problem(day, slot, now) == want


def test_open_days_skip_sunday_and_a_finished_today():
    assert open_days(SAT_6PM) == [date(2026, 12, 28), date(2026, 12, 29)]
    assert open_days(MON_10AM) == [date(2026, 12, 21), date(2026, 12, 22), date(2026, 12, 23), date(2026, 12, 24)]
