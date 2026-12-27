"""Rule-based understanding of customer replies, in English, Hinglish, Hindi and Tamil."""
from datetime import datetime, timedelta

import pytest

from app import agent
from app.agent import detect_intent, detect_language, parse_address, parse_day_slot, yes_no
from app.slots import IST, date_for, problem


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
    ("discount milega kya?", "hinglish"),  # a question in Hinglish, with none of the words above
    ("parcel kab aayega bataiye", "hinglish"),
    ("office khatam hone ke baad aa jana", "hinglish"),
    ("Can I pay online instead?", "en"),
    ("ok", None),            # too short to tell: keep the current language
    ("Yes, correct", None),
])
def test_detect_language(text, want):
    assert detect_language(text) == want


@pytest.mark.parametrize("text, want", [
    ("STOP", "opt_out"),
    ("stop.", "opt_out"),
    ("Please stop messaging me", "opt_out"),
    ("unsubscribe", "opt_out"),
    ("ab aur bhejna band karo", "opt_out"),
    ("मैसेज मत भेजो", "opt_out"),
    ("செய்தி அனுப்ப வேண்டாம்", "opt_out"),
    ("stop wasting my time, you idiots", "abuse"),
    ("You guys are stupid", "abuse"),
    ("worst service ever", None),  # a complaint, not abuse: only said to us ("you are useless") does it close the chat
    ("delivery boy is useless", None),
    ("you people are useless", "abuse"),
    ("no I don't want it", "rto"),
    ("no just return it", "rto"),
    ("no online, only cash", None),
    ("no cash, online", "prepaid"),
    ("Pagal ho kya", "abuse"),
    ("तुम लोग बेकार हो", "abuse"),
    ("நீங்கள் பயனற்றவர்கள்", "abuse"),
    ("can I get a discount?", "discount"),
    ("refund chahiye pehle", "discount"),
    ("deliver it for free", "discount"),
    ("छूट मिलेगी क्या", "discount"),
    ("தள்ளுபடி வேண்டும்", "discount"),
    ("I never ordered this", "rto"),
    ("Mujhe nahi chahiye", "rto"),
    ("please send it back", "rto"),
    ("cancel the order", "rto"),
    ("मैंने ऑर्डर नहीं किया", "rto"),
    ("நான் ஆர்டர் செய்யவில்லை", "rto"),
    ("can I pay by UPI?", "prepaid"),
    ("online payment karunga", "prepaid"),
    ("ऑनलाइन भुगतान करूँगा", "prepaid"),
    ("ஆன்லைனில் செலுத்துகிறேன்", "prepaid"),
    ("I'm free tomorrow evening", None),
    ("Haan sahi hai", None),
    ("kal shaam", None),
])
def test_detect_intent(text, want):
    assert detect_intent(text) == want


@pytest.mark.parametrize("text, want", [
    ("Wrong address. Correct one is Flat 7C, Neel Kamal Society, Ward 9, near Axis Bank ATM, pincode 560038",
     {"line1": "Flat 7C, Neel Kamal Society, Ward 9", "landmark": "Axis Bank ATM", "pincode": "560038"}),
    ("Flat 12B, Rose Villa, MG Road, opposite City Mall, 560001",
     {"line1": "Flat 12B, Rose Villa, MG Road", "landmark": "City Mall", "pincode": "560001"}),
    ("my address is 22/7 Park Street, behind post office, Kolkata 700016",
     {"line1": "22/7 Park Street", "landmark": "post office", "pincode": "700016", "city": "Kolkata"}),
    ("12, Gandhi Street, Adyar, Chennai 600020, near the post office",
     {"line1": "12, Gandhi Street, Adyar", "landmark": "the post office", "pincode": "600020", "city": "Chennai"}),
    ("मकान 3, गली 2, मंदिर के पास, पटना - 800012",
     {"line1": "मकान 3, गली 2", "landmark": "मंदिर", "pincode": "800012", "city": "पटना"}),
    ("வீடு 7, Anna Salai, கோவில் அருகில், சென்னை 600002",
     {"line1": "வீடு 7, Anna Salai", "landmark": "கோவில்", "pincode": "600002", "city": "சென்னை"}),
    ("my pincode is 411021", {"line1": None, "landmark": None, "pincode": "411021"}),
    ("haan sahi 411021", {"line1": None, "landmark": None, "pincode": "411021"}),
    ("H.No 45, Gali 3, Shiv mandir ke paas, pin: 110092",
     {"line1": "H.No 45, Gali 3", "landmark": "Shiv mandir", "pincode": "110092"}),
    ("पता गलत है। मकान 9, गली 4, हनुमान मंदिर के पास, पिनकोड 800012",
     {"line1": "मकान 9, गली 4", "landmark": "हनुमान मंदिर", "pincode": "800012"}),
    ("முகவரி தவறு. 5, Gandhi Street, bus stand அருகில், பின்கோடு 600020",
     {"line1": "5, Gandhi Street", "landmark": "bus stand", "pincode": "600020"}),
    ("Sorry, 411021 hai", {"line1": None, "landmark": None, "pincode": "411021"}),
    ("landmark is the big water tank", {"line1": None, "landmark": "the big water tank", "pincode": None}),
    ("near Hanuman temple", {"line1": None, "landmark": "Hanuman temple", "pincode": None}),
    ("Flat 7 Rose Villa 560001", {"line1": "Flat 7 Rose Villa", "landmark": None, "pincode": "560001"}),
    ("Flat 7C, Neel Kamal Society, pincode 41102",
     {"line1": "Flat 7C, Neel Kamal Society", "landmark": None, "pincode": "41102"}),
    ("tomorrow evening", {"line1": None, "landmark": None, "pincode": None}),
])
def test_parse_address(text, want):
    assert parse_address(text) == {"city": None} | want


@pytest.mark.parametrize("text, want", [
    ("sure", "yes"), ("yup, go ahead", "yes"), ("👍", "yes"), ("ji haan bilkul", "yes"),
    ("हाँ जी", "yes"), ("ஆமாம்", "yes"),
])
def test_more_ways_to_say_yes(text, want):
    assert yes_no(text) == want


MONDAY = 0


@pytest.mark.parametrize("text, want", [
    ("can you come thursday evening", (3, "evening")),
    ("Wednesday morning", (2, "morning")),
    ("guruvar ko shaam", (3, "evening")),
    ("गुरुवार शाम", (3, "evening")),
    ("வியாழன் மாலை", (3, "evening")),
    ("come on monday", (7, None)),            # today's weekday means next week, which is out of range
    ("tomorrow after 6 pm", (1, "evening")),
    ("kal 10 baje", (1, "morning")),
    ("कल दोपहर 2 बजे", (1, "afternoon")),
    ("tomorrow at 2:30pm", (1, "afternoon")),
    ("tomorrow 12 pm", (1, "afternoon")),   # noon starts the afternoon slot
    ("kal 12 baje", (1, "afternoon")),
    ("tomorrow 11 am", (1, "morning")),
    ("tomorrow 11 pm", (1, None)),            # outside delivery hours: ask for a slot
    ("Flat 302, pincode 560038", (None, None)),  # numbers in an address are not times
])
def test_weekdays_and_clock_times(text, want):
    assert parse_day_slot(text, today_weekday=MONDAY) == want



@pytest.mark.parametrize("text, want", [
    # A day said with "not", "busy", "till" or their Hindi/Tamil words is not the day the customer wants.
    ("not tomorrow, i'm out. thursday morning works", (3, "morning")),
    ("busy tomorrow, come wednesday evening", (2, "evening")),
    ("travelling till wednesday, deliver on thursday afternoon", (3, "afternoon")),
    ("can you come tomorrow, not today", (1, None)),
    ("kal nahi ho payega, budhwar shaam aa jao", (2, "evening")),
    ("कल मैं घर पर नहीं रहूँगा, गुरुवार शाम को भेज दीजिए", (3, "evening")),
    ("நாளை வேண்டாம், புதன்கிழமை மாலை வாங்க", (2, "evening")),
    ("not in the morning, evening please", (None, "evening")),
    ("don't come today", (None, None)),          # nothing left to book: ask
    ("can't do today or tomorrow. wednesday evening?", (2, "evening")),  # "not" covers both days in the list
    ("aaj ya kal nahi, parso subah", (2, "morning")),
    ("today and tomorrow are both fine", (0, None)),
    ("no, tomorrow evening", (1, "evening")),    # a leading "no" answers the question, it does not cancel the day
    ("tomorrow evening is fine, no problem", (1, "evening")),
    # Short forms and other spellings
    ("tmrw evng pls", (1, "evening")),
    ("tmrw mrng", (1, "morning")),
    ("budhwar dopahar mein bhej dena", (2, "afternoon")),
    ("guruwar ko subah", (3, "morning")),
])
def test_days_said_with_not_and_other_spellings(text, want):
    assert parse_day_slot(text, today_weekday=MONDAY) == want


@pytest.mark.parametrize("text, want", [
    ("don't cancel! please send it again tomorrow", None),
    ("please do not cancel it", None),
    ("I'll keep cash ready, not online", None),
    ("online nahi, cash dunga", None),
    ("ऑनलाइन नहीं, कैश दूँगा", None),
    ("I don't want it", "rto"),                   # the "not" here is part of the phrase
    ("mujhe nahi chahiye, wapas bhej do", "rto"),
    ("cancel it, I don't need it", "rto"),
    ("cash nahi hai online kar dunga", "prepaid"),  # the "nahi" belongs to the cash, not to online
    ("no cash with me, send payment link", "prepaid"),
    ("pls dont message me anymore", "opt_out"),
    ("do not message me again", "opt_out"),
    ("no more messages please", "opt_out"),
    ("mujhe link bhej do main abhi pay kar deti hoon", "prepaid"),
    ("send me the payment link", "prepaid"),
])
def test_choices_said_with_not_and_more_phrasings(text, want):
    assert detect_intent(text) == want


@pytest.mark.parametrize("text, want", [
    ("it's flat 7, rose villa, mg road. landmark opposite the petrol pump. pin 560038",
     {"line1": "flat 7, rose villa, mg road", "landmark": "the petrol pump", "pincode": "560038"}),
    ("ghar no 22, gali 3, landmark mandir ke paas, 600020",
     {"line1": "ghar no 22, gali 3", "landmark": "mandir", "pincode": "600020"}),
    ("The house number was missing. It is Flat 9, Lake View Road, near the bakery, 560038",
     {"line1": "Flat 9, Lake View Road", "landmark": "the bakery", "pincode": "560038"}),
    ("ghar ka number nahi tha. ghar 41, gali 6, 600020",
     {"line1": "ghar 41, gali 6", "landmark": None, "pincode": "600020"}),
])
def test_address_keeps_every_part_of_the_street(text, want):
    assert parse_address(text) == {"city": None} | want


@pytest.mark.parametrize("lang", agent.LANGS)
def test_the_return_phrase_the_bot_suggests_means_return(lang):
    text = agent.say("not_serviceable_way_out", lang, pincode="999998")
    quoted = text.split('"')[1]  # the reply tells the customer what to type, in quotes
    assert detect_intent(quoted) == "rto"


# Quick replies: every button, in every language, must mean what it says when sent as the customer's text.

LANGS = ["en", "hinglish", "hi", "ta"]


WED_10AM = datetime(2026, 12, 23, 10, 0, tzinfo=IST)


def meaning(text, today_weekday=WED_10AM.weekday()):
    """What the workflow will take a sent button to mean."""
    intent = agent.detect_intent(text)
    if intent:
        return intent
    day, slot = parse_day_slot(text, today_weekday)
    if day is not None and slot:
        return f"day {day} {slot}"
    return agent.yes_no(text)


@pytest.mark.parametrize("lang", LANGS)
def test_confirming_buttons_are_yes_then_change(lang):
    yes, change = agent.quick_replies("confirming", "CUSTOMER_NOT_REACHABLE", lang)
    assert meaning(yes["value"]) == "yes" and meaning(change["value"]) == "no"
    for q in (yes, change):  # must not read as a new day, slot or address, which would change the proposal instead
        assert parse_day_slot(q["value"]) == (None, None) and not any(agent.parse_address(q["value"]).values())


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("reason, want", [
    ("CUSTOMER_NOT_REACHABLE", ["day 1 morning", "day 1 evening", "day 2 morning"]),
    ("FUTURE_DELIVERY_REQUESTED", ["day 1 morning", "day 1 evening", "day 2 morning"]),
    ("COD_NOT_READY", ["prepaid", "day 1 morning", "day 1 evening", "rto"]),
    ("CUSTOMER_REFUSED", ["day 1 morning", "day 1 evening", "rto"]),
])
def test_first_buttons_mean_what_they_say(lang, reason, want):
    for state in ("contacted", "collecting"):
        replies = agent.quick_replies(state, reason, lang, now=WED_10AM)
        assert [meaning(q["value"]) for q in replies] == want
        assert all(q["label"] == q["value"] for q in replies)


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("reason", ["CUSTOMER_NOT_REACHABLE", "COD_NOT_READY", "CUSTOMER_REFUSED"])
def test_every_day_button_can_be_booked_on_every_day_of_the_week(lang, reason):
    # A button the bot offers must never be refused: no Sundays (on Friday "day after" is Sunday, on Saturday "tomorrow" is).
    for days in range(7):
        now = WED_10AM + timedelta(days=days)
        for q in agent.quick_replies("contacted", reason, lang, now=now):
            day, slot = parse_day_slot(q["value"], now.weekday())
            if day is not None:
                assert slot and problem(date_for(day, now), slot, now) is None, (now.strftime("%a"), q["value"])


def test_no_buttons_where_typing_is_needed_or_the_chat_is_over():
    assert agent.quick_replies("contacted", "ADDRESS_ISSUE", "en") is None  # an address has to be typed
    assert agent.quick_replies("collecting", "CUSTOMER_NOT_REACHABLE", "en", draft_type="address") is None
    for state in ("writing", "resolved", "failed", "human", "closed", "opted_out"):
        assert agent.quick_replies(state, "CUSTOMER_NOT_REACHABLE", "en") is None


@pytest.mark.parametrize("text, current, want", [
    ("12, Gandhi Street, Adyar, Chennai 600020, near the post office", "ta", "ta"),  # addresses are typed in Latin letters
    ("Flat 4, 12 Main Road, near the bank", "en", "en"),  # "main" is also a Hinglish word
    ("H.No 45, Gali 3, Shiv mandir ke paas", "hi", "hi"),
    ("Please deliver it tomorrow evening", "ta", "en"),  # a real sentence in another language still switches
    ("kal shaam bhej do bhai", "en", "hinglish"),
    ("discount milega kya?", "hinglish", "hinglish"),  # a Hinglish chat does not flip to English
    ("நாளை மாலை", "en", "ta"),  # a script change always switches, address or not
    ("ok", "hi", "hi"),
])
def test_reply_language(text, current, want):
    assert agent.reply_language(text, current) == want


@pytest.mark.parametrize("pincode, city", [
    ("560038", "Bengaluru"), ("600020", "Chennai"), ("110001", "Delhi"), ("400013", "Mumbai"),
    ("400601", None),  # Thane shares Mumbai's first three digits: not guessed
    ("248001", None),  # a city we do not list
])
def test_city_known_from_the_pincode(pincode, city):
    assert agent.city_of(pincode) == city
