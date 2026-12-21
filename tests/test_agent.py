"""Rule-based understanding of customer replies, in English, Hinglish, Hindi and Tamil."""
import pytest

from app.agent import detect_language, parse_day_slot, yes_no


@pytest.mark.parametrize("text, want", [
    ("Main bahar tha, parso subah aa jaana", (2, "morning")),
    ("tomorrow evening please", (1, "evening")),
    ("day after tomorrow, afternoon", (2, "afternoon")),
    ("Kal shaam ko bhej do", (1, "evening")),
    ("कल शाम को आइए", (1, "evening")),
    ("परसों सुबह ठीक है", (2, "morning")),
    ("நாளை மாலை வாருங்கள்.", (1, "evening")),
    ("நாளை மறுநாள் காலை", (2, "morning")),
    ("aaj dopahar", (0, "afternoon")),
    ("kal", (1, None)),
    ("shaam ko", (None, "evening")),
    ("I live in Kalyan Nagar", (None, None)),  # "kal" only as a whole word
    ("Aaj mausam kaisa hai?", (0, None)),
])
def test_parse_day_and_slot(text, want):
    assert parse_day_slot(text) == want


@pytest.mark.parametrize("text, want", [
    ("Yes, correct", "yes"),
    ("Haan sahi hai", "yes"),
    ("हाँ, सही है", "yes"),
    ("ஆம், சரி", "yes"),
    ("ok", "yes"),
    ("no", "no"),
    ("nahi, sahi nahi hai", "no"),
    ("नहीं", "no"),
    ("இல்லை", "no"),
    ("what is this?", None),
])
def test_yes_no(text, want):
    assert yes_no(text) == want


@pytest.mark.parametrize("text, want", [
    ("நாளை மாலை வாருங்கள்.", "ta"),
    ("कल शाम को आइए", "hi"),
    ("Main bahar tha, parso subah aa jaana", "hinglish"),
    ("I was not at home, please come tomorrow evening", "en"),
    ("ok", None),            # too short to tell: keep the current language
    ("Yes, correct", None),
])
def test_detect_language(text, want):
    assert detect_language(text) == want
