"""Understanding customer replies with local rules, and the agent's replies in four languages.

Rules run on our server, so phone numbers and addresses never leave it. A model may later handle what the
rules cannot; its output will still be checked by code.
"""
import re
from datetime import date, datetime

from app import slots

LANGS = ("en", "hinglish", "hi", "ta")
FROM_TMS = {"en": "en", "hi": "hi", "ta": "ta"}  # TMS preferred_language -> chat language

# Longest phrases first: "day after tomorrow" contains "tomorrow", "நாளை மறுநாள்" contains "நாளை".
DAY_WORDS = [
    (2, ["day after tomorrow", "day after", "parso", "parson", "परसों", "நாளை மறுநாள்", "நாளை மறுதினம்"]),
    (1, ["tomorrow", "tmrw", "tmr", "kal", "कल", "நாளை"]),
    (0, ["today", "aaj", "आज", "இன்று"]),
]
SLOT_WORDS = {
    "morning": ["morning", "mrng", "morn", "subah", "subha", "सुबह", "காலை"],
    "afternoon": ["afternoon", "noon", "dopahar", "dopehar", "दोपहर", "மதியம்"],
    "evening": ["evening", "evng", "evning", "shaam", "sham", "शाम", "மாலை"],
}
YES = ["yes", "yeah", "yep", "yup", "sure", "go ahead", "please do", "haan", "han", "ha", "haa", "ok", "okay", "correct",
       "sahi", "theek", "confirm", "bilkul", "हाँ", "हां", "सही", "ठीक", "बिल्कुल", "ஆம்", "ஆமா", "சரி", "👍", "👌", "✅"]
NO = ["no", "nope", "nahi", "nahin", "galat", "wrong", "नहीं", "नही", "गलत", "இல்லை", "வேண்டாம்"]
HINGLISH = {"hai", "hain", "nahi", "nahin", "haan", "kal", "parso", "aaj", "subah", "shaam", "dopahar", "theek",
            "sahi", "karo", "kar", "bhej", "bhejo", "ghar", "mein", "main", "mujhe", "mera", "meri", "aap", "ji",
            "tha", "thi", "ko", "ka", "ki", "se", "wala", "chahiye", "galat", "paas", "bhai",
            # question and filler words, so "discount milega kya?" keeps a Hinglish chat in Hinglish
            "kya", "kab", "kaise", "kyun", "kyu", "milega", "milegi", "hoga", "hogi", "aayega", "aayegi", "bhi", "aur",
            "abhi", "wapas", "karna", "karunga", "dunga", "accha", "acha", "achha", "kuch", "kitna", "bataiye", "batao",
            "ke", "baad", "pehle", "aa", "aana", "jana", "jaana", "raha", "rahi", "rahe", "hoon", "lena", "dena"}


def _has(text: str, word: str) -> bool:
    if word.isascii():  # whole words only, so "kal" does not match "Kalyan"
        return re.search(rf"\b{re.escape(word)}\b", text) is not None
    return word in text  # Devanagari/Tamil: vowel signs break \b, so match the phrase as written


WEEKDAYS = [
    ["monday", "mon", "somvar", "somwar", "सोमवार", "திங்கள்"],
    ["tuesday", "tue", "tues", "mangalvar", "mangalwar", "मंगलवार", "செவ்வாய்"],
    ["wednesday", "wed", "budhvar", "budhwar", "बुधवार", "புதன்"],
    ["thursday", "thu", "thurs", "guruvar", "guruwar", "veervar", "veerwar", "गुरुवार", "வியாழன்"],
    ["friday", "fri", "shukravar", "shukrawar", "शुक्रवार", "வெள்ளி"],
    ["saturday", "sat", "shanivar", "shaniwar", "शनिवार", "சனி"],
    ["sunday", "ravivar", "raviwar", "itwar", "रविवार", "ஞாயிறு"],
]
# "not tomorrow", "don't cancel", "kal nahi", "ऑनलाइन नहीं", "நாளை வேண்டாம்": the word next to these is not what is wanted.
# English and "mat" come before the word they cancel; Hindi, Hinglish and Tamil negations usually come after it.
NOT_BEFORE = ["not", "don't", "dont", "do not", "never", "can't", "cant", "cannot", "won't", "wont", "mat", "मत"]
NOT_AFTER = ["nahi", "nahin", "mat", "नहीं", "नही", "मत", "வேண்டாம்", "இல்லை", "முடியாது"]
# A day can also be ruled out by being busy or away until then: "busy tomorrow", "travelling till wednesday".
DAY_NOT_BEFORE = NOT_BEFORE + ["busy", "till", "until", "upto", "except", "no one", "nobody", "cancel", "instead of"]  # "cancel the morning one"
DAY_NOT_AFTER = NOT_AFTER + ["busy", "tak", "तक", "வரை", "cancel", "रद्द", "ரத்து"]  # "subah wala cancel karo", "सुबह वाला रद्द करो"
CLAUSE_END = re.compile(r"[,.;!?।]")
LIST_JOIN = {"or", "and", "nor", "ya", "aur", "या", "और", "அல்லது"}
# "6 pm", "2:30pm", "10 baje", "2 बजे". Only with am/pm/baje, so house numbers and pincodes are never read as times.
CLOCK = re.compile(r"(?<![\d:])(\d{1,2})(?::\d{2})?\s*(a\.?m\.?|p\.?m\.?|baje|बजे)")


def _slot_for_clock(t: str) -> str | None:
    m = CLOCK.search(t)
    if not m:
        return None
    hour, suffix = int(m.group(1)) % 12, m.group(2)
    if suffix.startswith("p") or (suffix in ("baje", "बजे") and hour <= 7):  # "6 baje" is evening, "12 baje" is noon
        hour += 12
    return "morning" if 6 <= hour < 12 else "afternoon" if 12 <= hour < 16 else "evening" if 16 <= hour < 21 else None


def _find_all(text: str, word: str):
    if word.isascii():
        return re.finditer(rf"\b{re.escape(word)}\b", text)
    return re.finditer(re.escape(word), text)


def _said_with_not(text: str, start: int, end: int, before: list[str], after: list[str]) -> bool:
    """Is the word at text[start:end] cancelled by a negation close to it, in the same clause?"""
    left = " ".join(CLAUSE_END.split(text[:start])[-1].split()[-3:])
    right = " ".join(CLAUSE_END.split(text[end:])[0].split()[:4])
    return any(_has(left, w) for w in before) or any(_has(right, w) for w in after)


def _first_wanted(text: str, groups) -> object | None:
    """The value of the first mention, by position, that is not said with "not". Longer phrases are taken first,
    so "day after tomorrow" is not also read as "tomorrow"."""
    found, taken = [], []
    for value, words in groups:
        for word in sorted(words, key=len, reverse=True):
            for m in _find_all(text, word):
                if not any(s < m.end() and m.start() < e for s, e in taken):
                    taken.append((m.start(), m.end()))
                    found.append((m.start(), m.end(), value))
    prev_end, prev_not = None, False
    for s, e, v in sorted(found, key=lambda f: f[0]):
        joined = prev_end is not None and text[prev_end:s].strip() in LIST_JOIN  # "can't do today or tomorrow"
        prev_end, prev_not = e, (joined and prev_not) or _said_with_not(text, s, e, DAY_NOT_BEFORE, DAY_NOT_AFTER)
        if not prev_not:
            return v
    return None


def parse_day_slot(text: str, today_weekday: int | None = None) -> tuple[int | None, str | None]:
    """Day as an offset from today (0 = today) and slot, each None if not mentioned (or only said with "not")."""
    t = text.lower()
    groups = [(("offset", o), words) for o, words in DAY_WORDS]
    if today_weekday is not None:
        groups += [(("weekday", wd), words) for wd, words in enumerate(WEEKDAYS)]
    day = _first_wanted(t, groups)
    if day is not None:
        kind, n = day
        day = n if kind == "offset" else (n - today_weekday) % 7 or 7  # "Monday" on a Monday means next week
    slot = _first_wanted(t, list(SLOT_WORDS.items()))
    return day, slot or _slot_for_clock(t)


# A yes that contains a "no" word: "no problem, go ahead", "koi baat nahi".
YES_DESPITE_NO = ["no problem", "no issue", "no issues", "no worries", "not a problem", "koi baat nahi", "koi baat nahin",
                  "koi dikkat nahi", "koi problem nahi", "कोई बात नहीं", "कोई दिक्कत नहीं", "பரவாயில்லை"]


def is_question(text: str) -> bool:
    """A question is never an answer to "Shall I confirm?": "ok but will the same boy come?" is not a yes."""
    return "?" in text or re.match(r"\W*(why|what|how|which|who|kyun|kyu|kya|kaise|kaun|क्यों|क्या|कैसे|ஏன்|என்ன)\b", text.lower()) is not None


def yes_no(text: str) -> str | None:
    t = text.lower()
    if any(_has(t, w) for w in YES_DESPITE_NO):
        t = re.sub("|".join(re.escape(w) for w in YES_DESPITE_NO), " ", t)
        return "no" if any(_has(t, w) for w in NO) else "yes"
    if any(_has(t, w) for w in NO):  # "nahi, sahi nahi hai" is a no
        return "no"
    if any(_has(t, w) for w in YES):
        return "yes"
    return None


def detect_language(text: str) -> str | None:
    """The language to reply in, or None when the message is too short to tell."""
    if re.search(r"[\u0b80-\u0bff]", text):
        return "ta"
    if re.search(r"[\u0900-\u097f]", text):
        return "hi"
    words = re.findall(r"[a-z']+", text.lower())
    if HINGLISH & set(words):
        return "hinglish"
    return "en" if len(words) >= 3 else None


MONTHS = {
    "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
    "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(),
    "ta": "ஜனவரி பிப்ரவரி மார்ச் ஏப்ரல் மே ஜூன் ஜூலை ஆகஸ்ட் செப்டம்பர் அக்டோபர் நவம்பர் டிசம்பர்".split(),
}
SLOT_NAMES = {
    "en": {"morning": "morning", "afternoon": "afternoon", "evening": "evening"},
    "hinglish": {"morning": "subah", "afternoon": "dopahar", "evening": "shaam"},
    "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"},
    "ta": {"morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை"},
}


def show_date(d: date, lang: str) -> str:
    return f"{d.day} {MONTHS.get(lang, MONTHS['en'])[d.month - 1]}"


TEXTS = {
    "opener_CUSTOMER_NOT_REACHABLE": {
        "en": "Hi {name}, this is Dellivery about your {brand} order. Our courier could not reach you. When should we try again? Today, tomorrow or day after; morning, afternoon or evening?",
        "hinglish": "Namaste {name}, Dellivery se aapke {brand} order ke baare mein. Courier aap tak nahi pahunch paaya. Dobara kab bhejein? Aaj, kal ya parso; subah, dopahar ya shaam?",
        "hi": "नमस्ते {name}, आपके {brand} ऑर्डर के बारे में Dellivery से संदेश। कूरियर आप तक नहीं पहुँच पाया। दोबारा कब भेजें? आज, कल या परसों; सुबह, दोपहर या शाम?",
        "ta": "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் பற்றி Dellivery-யிலிருந்து. கூரியர் உங்களை அணுக முடியவில்லை. மீண்டும் எப்போது கொண்டு வரலாம்? இன்று, நாளை அல்லது நாளை மறுநாள்; காலை, மதியம் அல்லது மாலை?",
    },
    "opener_FUTURE_DELIVERY_REQUESTED": {
        "en": "Hi {name}, this is Dellivery about your {brand} order. You asked us to come later. Which day and time suits you? Today, tomorrow or day after; morning, afternoon or evening?",
        "hinglish": "Namaste {name}, Dellivery se aapke {brand} order ke baare mein. Aapne baad mein aane ko kaha tha. Kaunsa din aur time theek rahega? Aaj, kal ya parso; subah, dopahar ya shaam?",
        "hi": "नमस्ते {name}, आपके {brand} ऑर्डर के बारे में Dellivery से संदेश। आपने बाद में आने को कहा था। कौन सा दिन और समय ठीक रहेगा? आज, कल या परसों; सुबह, दोपहर या शाम?",
        "ta": "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் பற்றி Dellivery-யிலிருந்து. பின்னர் வரச் சொன்னீர்கள். எந்த நாள், எந்த நேரம் வசதி? இன்று, நாளை அல்லது நாளை மறுநாள்; காலை, மதியம் அல்லது மாலை?",
    },
    "opener_ADDRESS_ISSUE": {
        "en": "Hi {name}, this is Dellivery about your {brand} order. Our courier could not find your address. Please send your house number, street, a landmark and the 6-digit pincode.",
        "hinglish": "Namaste {name}, Dellivery se aapke {brand} order ke baare mein. Courier aapka address nahi dhoondh paaya. Kripya house number, street, landmark aur 6-digit pincode bhejein.",
        "hi": "नमस्ते {name}, आपके {brand} ऑर्डर के बारे में Dellivery से संदेश। कूरियर आपका पता नहीं ढूँढ पाया। कृपया मकान नंबर, गली, कोई लैंडमार्क और 6 अंकों का पिनकोड भेजें।",
        "ta": "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் பற்றி Dellivery-யிலிருந்து. கூரியரால் உங்கள் முகவரியைக் கண்டுபிடிக்க முடியவில்லை. வீட்டு எண், தெரு, அருகிலுள்ள அடையாளம் மற்றும் 6 இலக்க பின்கோடு அனுப்புங்கள்.",
    },
    "opener_COD_NOT_READY": {
        "en": "Hi {name}, this is Dellivery about your {brand} order. Cash was not ready at delivery. Would you like to pay online instead, or pick a new day and time?",
        "hinglish": "Namaste {name}, Dellivery se aapke {brand} order ke baare mein. Delivery ke time cash ready nahi tha. Kya aap online pay karna chahenge, ya naya din aur time chunenge?",
        "hi": "नमस्ते {name}, आपके {brand} ऑर्डर के बारे में Dellivery से संदेश। डिलीवरी के समय नकद तैयार नहीं था। क्या आप ऑनलाइन भुगतान करना चाहेंगे, या नया दिन और समय चुनेंगे?",
        "ta": "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் பற்றி Dellivery-யிலிருந்து. டெலிவரியின் போது பணம் தயாராக இல்லை. ஆன்லைனில் செலுத்த விரும்புகிறீர்களா, அல்லது புதிய நாள் மற்றும் நேரம் தேர்வு செய்கிறீர்களா?",
    },
    "opener_CUSTOMER_REFUSED": {
        "en": "Hi {name}, this is Dellivery about your {brand} order. It was marked as refused. Do you still want it? If yes, tell us a day and time.",
        "hinglish": "Namaste {name}, Dellivery se aapke {brand} order ke baare mein. Yeh refused mark hua hai. Kya aapko abhi bhi chahiye? Haan toh din aur time batayein.",
        "hi": "नमस्ते {name}, आपके {brand} ऑर्डर के बारे में Dellivery से संदेश। इसे लेने से मना किया गया दर्ज है। क्या आपको अभी भी चाहिए? हाँ तो दिन और समय बताइए।",
        "ta": "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் பற்றி Dellivery-யிலிருந்து. இது மறுக்கப்பட்டதாக பதிவாகியுள்ளது. இன்னும் வேண்டுமா? வேண்டுமென்றால் நாள் மற்றும் நேரம் சொல்லுங்கள்.",
    },
    "ask_slot": {
        "en": "Which time: morning, afternoon or evening?",
        "hinglish": "Kis time? Subah, dopahar ya shaam?",
        "hi": "किस समय? सुबह, दोपहर या शाम?",
        "ta": "எந்த நேரம்? காலை, மதியம் அல்லது மாலை?",
    },
    "ask_day": {
        "en": "Which day: today, tomorrow or day after?",
        "hinglish": "Kis din? Aaj, kal ya parso?",
        "hi": "किस दिन? आज, कल या परसों?",
        "ta": "எந்த நாள்? இன்று, நாளை அல்லது நாளை மறுநாள்?",
    },
    "ask_day_slot": {
        "en": "When should we deliver again? Tell me a day (today, tomorrow, day after) and a time (morning, afternoon, evening).",
        "hinglish": "Delivery dobara kab karein? Din (aaj, kal, parso) aur time (subah, dopahar, shaam) batayein.",
        "hi": "डिलीवरी दोबारा कब करें? दिन (आज, कल, परसों) और समय (सुबह, दोपहर, शाम) बताइए।",
        "ta": "மீண்டும் எப்போது டெலிவரி செய்யலாம்? நாள் (இன்று, நாளை, நாளை மறுநாள்) மற்றும் நேரம் (காலை, மதியம், மாலை) சொல்லுங்கள்.",
    },
    "confirm_reattempt": {
        "en": "Delivery on {date}, {slot}. Shall I confirm? (yes / no)",
        "hinglish": "Delivery {date}, {slot}. Confirm kar doon? (haan / nahi)",
        "hi": "डिलीवरी {date}, {slot}। क्या मैं पक्का कर दूँ? (हाँ / नहीं)",
        "ta": "டெலிவரி {date}, {slot}. உறுதி செய்யலாமா? (ஆம் / இல்லை)",
    },
    "done_reattempt": {
        "en": "Done. Your {brand} order will come on {date}, {slot}.",
        "hinglish": "Ho gaya. Aapka {brand} order {date}, {slot} aayega.",
        "hi": "हो गया। आपका {brand} ऑर्डर {date}, {slot} आएगा।",
        "ta": "முடிந்தது. உங்கள் {brand} ஆர்டர் {date}, {slot} வரும்.",
    },
    "already_booked": {
        "en": "Your delivery is booked for {date}, {slot}.",
        "hinglish": "Aapki delivery {date}, {slot} ke liye booked hai.",
        "hi": "आपकी डिलीवरी {date}, {slot} के लिए बुक है।",
        "ta": "உங்கள் டெலிவரி {date}, {slot} க்கு பதிவு செய்யப்பட்டுள்ளது.",
    },
    "change_to_desk": {
        "en": "Your order was already updated with the courier. I have asked our desk to help you change it; they will reply here.",
        "hinglish": "Aapka order courier ke saath update ho chuka hai. Badalne ke liye maine hamari desk team ko bata diya hai, woh yahin reply karenge.",
        "hi": "आपका ऑर्डर कूरियर के साथ अपडेट हो चुका है। इसे बदलने के लिए मैंने हमारी डेस्क टीम को बता दिया है, वे यहीं जवाब देंगे।",
        "ta": "உங்கள் ஆர்டர் ஏற்கனவே கூரியருடன் புதுப்பிக்கப்பட்டது. மாற்ற எங்கள் குழுவிடம் சொல்லியிருக்கிறேன்; அவர்கள் இங்கே பதில் அளிப்பார்கள்.",
    },
    "already_updated": {
        "en": "This order was already updated in another chat, so nothing more was changed.",
        "hinglish": "Yeh order pehle hi doosri chat mein update ho chuka hai, isliye kuch aur nahi badla.",
        "hi": "यह ऑर्डर पहले ही दूसरी चैट में अपडेट हो चुका है, इसलिए और कुछ नहीं बदला गया।",
        "ta": "இந்த ஆர்டர் ஏற்கனவே வேறு உரையாடலில் புதுப்பிக்கப்பட்டது, அதனால் வேறு எதுவும் மாற்றப்படவில்லை.",
    },
    "what_change": {
        "en": "No problem. Which day and time suits you?",
        "hinglish": "Koi baat nahi. Kaunsa din aur time theek rahega?",
        "hi": "कोई बात नहीं। कौन सा दिन और समय ठीक रहेगा?",
        "ta": "பரவாயில்லை. எந்த நாள், எந்த நேரம் வசதி?",
    },
    "sunday": {
        "en": "We do not deliver on Sundays. Please pick another day.",
        "hinglish": "Sunday ko delivery nahi hoti. Koi aur din batayein.",
        "hi": "रविवार को डिलीवरी नहीं होती। कोई और दिन बताइए।",
        "ta": "ஞாயிற்றுக்கிழமை டெலிவரி இல்லை. வேறு நாள் சொல்லுங்கள்.",
    },
    "slot_passed": {
        "en": "That time has already started today. Please pick a later time or another day.",
        "hinglish": "Aaj ka woh time nikal chuka hai. Koi aur time ya din batayein.",
        "hi": "आज का वह समय निकल चुका है। कोई और समय या दिन बताइए।",
        "ta": "இன்றைய அந்த நேரம் கடந்துவிட்டது. வேறு நேரம் அல்லது நாள் சொல்லுங்கள்.",
    },
    "out_of_range": {
        "en": "We can deliver again only from today up to 3 days ahead. Please pick another day.",
        "hinglish": "Hum aaj se 3 din ke andar hi dobara delivery kar sakte hain. Koi aur din batayein.",
        "hi": "हम आज से 3 दिन के अंदर ही दोबारा डिलीवरी कर सकते हैं। कोई और दिन बताइए।",
        "ta": "இன்று முதல் 3 நாட்களுக்குள் மட்டுமே மீண்டும் டெலிவரி செய்ய முடியும். வேறு நாள் சொல்லுங்கள்.",
    },
    "rejected": {
        "en": "The courier could not accept that time. Please pick another day or time.",
        "hinglish": "Courier ne woh time accept nahi kiya. Koi aur din ya time batayein.",
        "hi": "कूरियर ने वह समय स्वीकार नहीं किया। कोई और दिन या समय बताइए।",
        "ta": "கூரியர் அந்த நேரத்தை ஏற்கவில்லை. வேறு நாள் அல்லது நேரம் சொல்லுங்கள்.",
    },
    "reminder": {  # the one reminder after 2 quiet hours (app/jobs.py); no promises, STOP always works
        "en": "Hi again from Dellivery about your {brand} order. Reply here whenever you can and we will help you with it. Reply STOP to stop these messages.",
        "hinglish": "Dellivery se phir se, aapke {brand} order ke baare mein. Jab time mile yahan reply karein, hum madad karenge. Messages band karne ke liye STOP likhein.",
        "hi": "Dellivery की ओर से फिर से, आपके {brand} ऑर्डर के बारे में। समय मिलने पर यहाँ जवाब दें, हम आपकी मदद करेंगे। संदेश बंद करने के लिए STOP लिखें।",
        "ta": "உங்கள் {brand} ஆர்டர் பற்றி Dellivery மீண்டும் தொடர்பு கொள்கிறது. நேரம் கிடைக்கும்போது இங்கே பதில் அனுப்புங்கள், நாங்கள் உதவுவோம். செய்திகளை நிறுத்த STOP என அனுப்புங்கள்.",
    },
    "checking": {
        "en": "We are confirming this with the courier and will update you shortly. Our team has been alerted.",
        "hinglish": "Hum courier se confirm kar rahe hain aur jaldi batayenge. Hamari team ko bata diya gaya hai.",
        "hi": "हम कूरियर से इसकी पुष्टि कर रहे हैं और जल्द बताएँगे। हमारी टीम को सूचना दे दी गई है।",
        "ta": "இதை கூரியருடன் சரிபார்க்கிறோம், விரைவில் தெரிவிப்போம். எங்கள் குழுவுக்கு தகவல் அனுப்பப்பட்டது.",
    },
    "busy": {
        "en": "One moment, I am updating your shipment.",
        "hinglish": "Ek minute, aapki shipment update kar raha hoon.",
        "hi": "एक पल, आपकी शिपमेंट अपडेट कर रहा हूँ।",
        "ta": "ஒரு நிமிடம், உங்கள் ஷிப்மென்டை புதுப்பிக்கிறேன்.",
    },
}


def say(key: str, lang: str, **values) -> str:
    texts = TEXTS[key]
    return texts.get(lang, texts["en"]).format(**values)


def opener(reason_code: str, lang: str, name: str, brand: str) -> str:
    key = f"opener_{reason_code}" if f"opener_{reason_code}" in TEXTS else "opener_CUSTOMER_NOT_REACHABLE"
    return say(key, lang, name=name, brand=brand)


# "band karo" (stop it) is STOP only when it is about the messages: "cash on delivery band karo" is about paying.
MESSAGES_BAND = r"\bband kar.*\b(messages?|msgs?|sms|whatsapp)\b|\b(messages?|msgs?|sms|whatsapp)\b.*\bband kar"
# Insults and complaints close the chat only when said to us ("you are useless", "tum log pagal ho") or when the message is
# nothing but the insult ("idiots!"). "The courier is an idiot" or "worst service" is an angry customer we can still help.
ALWAYS_ABUSE = ["go to hell", "shut up", "dimaag mat", "pareshan mat", "परेशान मत", "தொல்லை"]
COMPLAINT = ["useless", "worst", "nonsense", "rubbish", "wasting my time", "bekaar", "bakwas", "बेकार", "बकवास", "घटिया",
             "பயனற்ற", "மோசமான"]
AT_US = ["you", "u", "tum", "tu", "aap", "ho", "tumne", "aapne", "तुम", "तू", "आप", "हो", "நீங்கள்", "நீ"]  # "pagal ho kya": "ho" is "are you"

# Intents that override whatever the conversation was doing, checked in this order.
# Latin phrases match whole words; Devanagari and Tamil phrases match as written.
INTENTS = [
    ("opt_out", [r"^\W*(please\W+)?stop(\W+please)?\W*$", r"^\W*unsubscribe\W*$", "stop messag", "stop send", "stop text", "stop contact",
                 "stop bhej", "bhejna band", r"^\W*(ab\W+)?band karo\W*$", MESSAGES_BAND, "opt out", "message mat", "msg mat",
                 "don't message me", "dont message me", "do not message me", "don't text me", "dont text me",
                 "do not text me", "don't contact me", "dont contact me", "do not contact me", "no more message",
                 "मैसेज मत", "संदेश मत", "मैसेज बंद", "செய்தி அனுப்ப வேண்டாம்", "நிறுத்துங்கள்", "நிறுத்து"]),
    ("abuse", ["idiot", "stupid", "go to hell", "bloody", "shut up", "pagal", "dimaag mat", "ullu", "gadha", "kamina",
               "pareshan mat", "पागल", "बेवकूफ", "परेशान मत", "தொல்லை", "முட்டாள்"] + COMPLAINT),
    ("discount", ["discount", "refund", "cashback", "for free", "free delivery", "free mein", r"\d+\s*% off",
                  "chhoot", "chhut", "paise wapas", "paisa wapas", "छूट", "रिफंड", "डिस्काउंट", "पैसे वापस",
                  "தள்ளுபடி", "ரீஃபண்ட்", "இலவசம்", "இலவச"]),
    ("rto", ["never ordered", "not ordered", "didn't order", "did not order", "don't want", "do not want",
             "no longer want", "cancel", "return it", "send it back", "take it back", "send back", "take back",
             "nahi chahiye", "nahin chahiye", "order nahi kiya", "order hi nahi", "wapas le", "wapas bhej",
             "नहीं चाहिए", "ऑर्डर नहीं किया", "रद्द", "वापस ले", "वापस भेज",
             "ஆர்டர் செய்யவில்லை", "ரத்து", "இனி வேண்டாம்", "எனக்கு வேண்டாம்", "இது வேண்டாம்", "திருப்பி அனுப்"]),
    ("prepaid", ["online", "upi", "prepaid", "pay now", "payment link", "pay link", "gpay", "google pay", "paytm",
                 "phonepe", "link bhej", "send link", "send me the link", "send the link",
                 "ऑनलाइन", "यूपीआई", "लिंक भेज", "ஆன்லைன", "யுபிஐ", "லிங்க் அனுப்ப"]),  # Tamil stem: a suffix replaces the final ்
]


def _search(text: str, phrase: str) -> re.Match | None:
    if phrase.startswith("^") or "\\" in phrase:  # a regular expression
        return re.search(phrase, text)
    if phrase.isascii():  # from the start of a word: "stop messag" matches "stop messaging"
        return re.search(rf"\b{re.escape(phrase)}", text)
    return re.search(re.escape(phrase), text)


def _wanted(text: str, name: str, phrase: str) -> bool:
    m = _search(text, phrase)
    if m is None:
        return False
    if name == "abuse" and phrase not in ALWAYS_ABUSE and not any(_has(text, w) for w in AT_US) and (
            phrase in COMPLAINT or len(text.split()) > 3):  # complaints need "you"; a bare insult ("idiots!") does not
        return False
    if name == "prepaid" and re.search(r"\b(order(ed)?|bought|purchased|kharida)\b(\s+\S+){0,2}\s*$", text[:m.start()]):
        return False  # "I ordered this online" says how they shopped, not how they will pay
    if name == "rto" and re.match(r"\s+(to\s+)?(pay|cash|cod)\b", text[m.end():]):
        return False  # "I don't want to pay cash" is about paying, not about the order
    if name in ("rto", "prepaid"):  # "don't cancel", "not online", "online nahi"; "don't want" carries its own "not"
        extra = ["no"] if name == "prepaid" else []  # "no online, only cash"; but "no, I don't want it" is still a return
        return not _said_with_not(text, m.start(), m.end(), NOT_BEFORE + extra, NOT_AFTER)
    return True


def detect_intent(text: str) -> str | None:
    t = " ".join(text.lower().split())
    return next((name for name, phrases in INTENTS if any(_wanted(t, name, p) for p in phrases)), None)


NOT_WANT = ["don't want", "dont want", "do not want", "no longer want", "nahi chahiye", "nahin chahiye", "नहीं चाहिए",
            "வேண்டாம்"]
KEEP = ["i want it", "i still want", "i need it", "want the order", "want my order", "mujhe chahiye", "chahiye mujhe",
        "मुझे चाहिए", "எனக்கு வேண்டும்"]


def keeps_order(text: str) -> bool:
    """ "why return it? I want it": the customer still wants the order, whatever words about returning it contain."""
    t = " ".join(text.lower().split())
    if any(_has(t, w) for w in NOT_WANT):  # "nahi chahiye mujhe" holds "chahiye mujhe"
        return False
    return any(_has(t, w) and not _said_with_not(t, t.find(w), t.find(w) + len(w), NOT_BEFORE, NOT_AFTER) for w in KEEP)


# Addresses are read here, on our server, so they never go to a third-party model.
PINCODE = re.compile(r"(?<!\d)(\d{5,7})(?!\d)")
LANDMARK_BEFORE = re.compile(r"^(?:landmark(?:\s+is)?|near(?:by)?|nr\.?|opp(?:osite)?\.?|behind|beside|next to|close to)\s*[:\-]?\s*(.+)$", re.I)
LANDMARK_AFTER = re.compile(r"^(.+?)\s+(?:ke\s+(?:paas|pass|saamne|samne|peeche)|के\s+(?:पास|सामने|पीछे)|அருகில்|அருகே|எதிரில்|பின்னால்)$", re.I)
HOUSE_WORD = re.compile(r"(?i)\b(?:flat|house|ghar|h\.?\s?no\.?|plot|door|shop|room|block|building|bldg|apt|no\.)|#|मकान|வீடு")
# Sentences inside one comma part ("mg road. landmark ..."). Not after a short abbreviation: "No. 5", "opp. mall".
SENTENCE = re.compile(r"(?:(?<=[^\W\d_]{3})|(?<=[\u0900-\u0dff]{2}))(?<!\bopp)(?<!\bapt)(?<!\bbldg)[.।!?]\s+")
SENTENCE_END = re.compile(r"[.।:!?]\s+")
PIN_LABEL = re.compile(r"(?i)(?:\b(?:pin\s*code|pincode|pin)\b(?:\s+(?:is|hai|number))?|पिन\s*कोड|पिनकोड|பின்கோடு|பின் கோடு)\W*$")
# A word: no spaces, digits or punctuation (Python's \w misses Hindi and Tamil vowel signs).
CITY = re.compile(r"[^\s\d!-/:-@\[-`{-~।]{3,}(?:\s+[^\s\d!-/:-@\[-`{-~।]{3,}){0,2}")
NOT_CITY = HINGLISH | {"the", "and", "but", "sorry", "please", "here", "this", "new", "address", "correct", "actually", "yes",
                       "pin", "pincode", "code"}


# ponytail: a few big cities whose pincodes start this way; anything else falls back to the shipment's city.
# Mumbai only from 4000/4001: Thane and Navi Mumbai share "400". A full pincode directory would replace this.
PIN_CITY = {"110": "Delhi", "4000": "Mumbai", "4001": "Mumbai", "560": "Bengaluru", "600": "Chennai", "700": "Kolkata",
            "500": "Hyderabad", "380": "Ahmedabad"}


def city_of(pincode: str) -> str | None:
    """The city a pincode is in, when it is one we know for sure."""
    return PIN_CITY.get(pincode[:4]) or PIN_CITY.get(pincode[:3])


def parse_address(text: str) -> dict:
    """Split an address message into line1, landmark, pincode and city (each None if absent).
    The city is read only when it is written just before the pincode ("Chennai 600020")."""
    found = {"line1": None, "landmark": None, "pincode": None, "city": None}
    pins = PINCODE.findall(text)
    if pins:
        found["pincode"] = pins[-1]
    parts = [s.strip() for p in text.split(",") for s in SENTENCE.split(p) if s.strip()]
    line = []
    for part in parts:
        if found["pincode"] and found["pincode"] in part:  # keep only what comes before the pincode, minus its label
            part = PIN_LABEL.sub("", part[: part.rfind(found["pincode"])]).strip(" :-–")
            words = SENTENCE_END.split(part)[-1].split()
            while words and (len(words[0]) < 3 or words[0].lower() in NOT_CITY):
                words.pop(0)  # "but it is Pune 411001"
            if words and CITY.fullmatch(" ".join(words)) and not NOT_CITY & {w.lower() for w in words}:
                found["city"] = " ".join(words)  # "Kolkata 700016"
                continue
            if not part:
                continue
        chunk = SENTENCE_END.split(part)[-1].strip()  # drop "The address is wrong. It is ..."
        m = LANDMARK_BEFORE.match(chunk) or LANDMARK_AFTER.match(chunk)
        if m:
            mark = m.group(1).strip(" .")
            inner = LANDMARK_BEFORE.match(mark) or LANDMARK_AFTER.match(mark)  # "landmark: opposite the petrol pump"
            found["landmark"] = (inner.group(1) if inner else mark).strip(" .")
            continue
        if not line:  # the address starts at the house number; "House no is missing." has none, so it is skipped
            start = (HOUSE_WORD.search(chunk) or re.search(r"\S*\d", chunk)) if re.search(r"\d", chunk) else None
            if not start:
                continue
            chunk = chunk[start.start():]
        line.append(re.sub(r"\s+not\s+\S+$", "", chunk.strip(" ."), flags=re.I))  # "flat 21 not 12": keep the correction only
    if line:
        found["line1"] = ", ".join(line)
    return found


def reply_language(text: str, current: str) -> str:
    """Addresses are typed in Latin letters whatever the customer speaks, and street names hold words like "main":
    an address-like message never switches the chat to English or Hinglish. A Hindi or Tamil script always counts."""
    lang = detect_language(text)
    if lang in ("en", "hinglish"):
        found = parse_address(text)
        if found["pincode"] or found["landmark"] or HOUSE_WORD.search(text):
            return current
    return lang or current


TEXTS.update({
    "ask_address": {
        "en": "Please send your full address: house or flat number, street, a landmark and the 6-digit pincode.",
        "hinglish": "Kripya poora address bhejein: house/flat number, street, landmark aur 6-digit pincode.",
        "hi": "कृपया पूरा पता भेजें: मकान/फ़्लैट नंबर, गली, कोई लैंडमार्क और 6 अंकों का पिनकोड।",
        "ta": "முழு முகவரியை அனுப்புங்கள்: வீடு/பிளாட் எண், தெரு, அருகிலுள்ள அடையாளம் மற்றும் 6 இலக்க பின்கோடு.",
    },
    "ask_line1": {
        "en": "Please send your house or flat number and street.",
        "hinglish": "Kripya house/flat number aur street bhejein.",
        "hi": "कृपया मकान/फ़्लैट नंबर और गली बताइए।",
        "ta": "வீடு/பிளாட் எண் மற்றும் தெருவை அனுப்புங்கள்.",
    },
    "ask_landmark": {
        "en": "Please send a landmark near your house, like a shop, temple or school.",
        "hinglish": "Ghar ke paas koi landmark batayein, jaise dukaan, mandir ya school.",
        "hi": "घर के पास कोई लैंडमार्क बताइए, जैसे दुकान, मंदिर या स्कूल।",
        "ta": "உங்கள் வீட்டின் அருகிலுள்ள ஒரு அடையாளத்தை சொல்லுங்கள், உதாரணமாக கடை, கோயில் அல்லது பள்ளி.",
    },
    "ask_pincode": {
        "en": "Please send your 6-digit pincode.",
        "hinglish": "Kripya apna 6-digit pincode bhejein.",
        "hi": "कृपया अपना 6 अंकों का पिनकोड भेजें।",
        "ta": "உங்கள் 6 இலக்க பின்கோடை அனுப்புங்கள்.",
    },
    "bad_pincode": {
        "en": "That pincode doesn't look right. Please send all 6 digits.",
        "hinglish": "Yeh pincode sahi nahi lag raha. Kripya poore 6 digit bhejein.",
        "hi": "यह पिनकोड सही नहीं लग रहा। कृपया पूरे 6 अंक भेजें।",
        "ta": "இந்த பின்கோடு சரியாக இல்லை. 6 இலக்கங்களையும் அனுப்புங்கள்.",
    },
    "not_serviceable": {
        "en": "We don't deliver to pincode {pincode}. Please check it and send the correct pincode.",
        "hinglish": "Pincode {pincode} par hum delivery nahi karte. Kripya check karke sahi pincode bhejein.",
        "hi": "पिनकोड {pincode} पर हम डिलीवरी नहीं करते। कृपया जाँच कर सही पिनकोड भेजें।",
        "ta": "பின்கோடு {pincode}-க்கு நாங்கள் டெலிவரி செய்வதில்லை. சரிபார்த்து சரியான பின்கோடை அனுப்புங்கள்.",
    },
    "not_serviceable_way_out": {
        "en": 'We don\'t deliver to pincode {pincode} either. Send another pincode, or reply "return it" and we will send the order back.',
        "hinglish": 'Pincode {pincode} par bhi hum delivery nahi karte. Doosra pincode bhejein, ya "wapas bhej do" likhein, hum order wapas bhej denge.',
        "hi": 'पिनकोड {pincode} पर भी हम डिलीवरी नहीं करते। दूसरा पिनकोड भेजें, या "वापस भेज दो" लिखें, हम ऑर्डर वापस भेज देंगे।',
        "ta": 'பின்கோடு {pincode}-க்கும் நாங்கள் டெலிவரி செய்வதில்லை. வேறு பின்கோடை அனுப்புங்கள், அல்லது "திருப்பி அனுப்புங்கள்" என்று பதில் அனுப்பினால் ஆர்டரைத் திருப்பி அனுப்புவோம்.',
    },
    "confirm_address": {
        "en": "New address: {line1}, near {landmark}, {city} {pincode}. Shall I confirm? (yes / no)",
        "hinglish": "Naya address: {line1}, {landmark} ke paas, {city} {pincode}. Confirm kar doon? (haan / nahi)",
        "hi": "नया पता: {line1}, {landmark} के पास, {city} {pincode}। क्या मैं पक्का कर दूँ? (हाँ / नहीं)",
        "ta": "புதிய முகவரி: {line1}, {landmark} அருகில், {city} {pincode}. உறுதி செய்யலாமா? (ஆம் / இல்லை)",
    },
    "done_address": {
        "en": "Done. Your address is updated and the courier will use it on the next attempt.",
        "hinglish": "Ho gaya. Aapka address update ho gaya hai, courier agli baar isi par aayega.",
        "hi": "हो गया। आपका पता अपडेट हो गया है, कूरियर अगली बार इसी पर आएगा।",
        "ta": "முடிந்தது. உங்கள் முகவரி புதுப்பிக்கப்பட்டது, அடுத்த முறை கூரியர் இதைப் பயன்படுத்தும்.",
    },
    "confirm_prepaid": {
        "en": "I will switch this order to online payment and you will get a payment link. Shall I confirm? (yes / no)",
        "hinglish": "Main is order ko online payment par switch kar doon, aapko payment link milega. Confirm kar doon? (haan / nahi)",
        "hi": "मैं इस ऑर्डर को ऑनलाइन भुगतान पर बदल दूँ, आपको भुगतान लिंक मिलेगा। क्या मैं पक्का कर दूँ? (हाँ / नहीं)",
        "ta": "இந்த ஆர்டரை ஆன்லைன் பணம் செலுத்தலுக்கு மாற்றுகிறேன், உங்களுக்கு பணம் செலுத்தும் இணைப்பு வரும். உறுதி செய்யலாமா? (ஆம் / இல்லை)",
    },
    "done_prepaid": {
        "en": "Done. Your order is now set to online payment. Pay here: {link}",
        "hinglish": "Ho gaya. Aapka order ab online payment par hai. Yahan pay karein: {link}",
        "hi": "हो गया। आपका ऑर्डर अब ऑनलाइन भुगतान पर है। यहाँ भुगतान करें: {link}",
        "ta": "முடிந்தது. உங்கள் ஆர்டர் இப்போது ஆன்லைன் பணம் செலுத்தலில் உள்ளது. இங்கே செலுத்துங்கள்: {link}",
    },
    "done_prepaid_no_link": {
        "en": "Done. Your order is now set to online payment. You will get a payment link shortly.",
        "hinglish": "Ho gaya. Aapka order ab online payment par hai. Payment link jaldi milega.",
        "hi": "हो गया। आपका ऑर्डर अब ऑनलाइन भुगतान पर है। भुगतान लिंक जल्द मिलेगा।",
        "ta": "முடிந்தது. உங்கள் ஆர்டர் இப்போது ஆன்லைன் பணம் செலுத்தலில் உள்ளது. பணம் செலுத்தும் இணைப்பு விரைவில் வரும்.",
    },
    "confirm_rto": {
        "en": "Okay. We will return this {brand} order and not deliver it. Shall I confirm? (yes / no)",
        "hinglish": "Theek hai. Hum yeh {brand} order wapas bhej denge, delivery nahi hogi. Confirm kar doon? (haan / nahi)",
        "hi": "ठीक है। हम यह {brand} ऑर्डर वापस भेज देंगे, डिलीवरी नहीं होगी। क्या मैं पक्का कर दूँ? (हाँ / नहीं)",
        "ta": "சரி. இந்த {brand} ஆர்டரை திருப்பி அனுப்புவோம், டெலிவரி செய்ய மாட்டோம். உறுதி செய்யலாமா? (ஆம் / இல்லை)",
    },
    "done_rto": {
        "en": "Done. This order will be returned. Sorry for the trouble.",
        "hinglish": "Ho gaya. Yeh order wapas bhej diya jayega. Pareshani ke liye maafi.",
        "hi": "हो गया। यह ऑर्डर वापस भेज दिया जाएगा। परेशानी के लिए माफ़ी।",
        "ta": "முடிந்தது. இந்த ஆர்டர் திருப்பி அனுப்பப்படும். சிரமத்திற்கு மன்னிக்கவும்.",
    },
    "opted_out": {
        "en": "You will not get any more messages from us about your orders.",
        "hinglish": "Aapko ab hamari taraf se koi message nahi aayega.",
        "hi": "आपको अब हमारी ओर से कोई संदेश नहीं आएगा।",
        "ta": "இனி எங்களிடமிருந்து உங்களுக்கு எந்த செய்தியும் வராது.",
    },
    "close_politely": {
        "en": "Sorry for the trouble. We will not message you about this again. If you need help, contact {support}.",
        "hinglish": "Pareshani ke liye maafi. Is baare mein hum dobara message nahi karenge. Madad chahiye toh {support} se sampark karein.",
        "hi": "परेशानी के लिए माफ़ी। इस बारे में हम दोबारा संदेश नहीं करेंगे। मदद चाहिए तो {support} से संपर्क करें।",
        "ta": "சிரமத்திற்கு மன்னிக்கவும். இது பற்றி மீண்டும் செய்தி அனுப்ப மாட்டோம். உதவி தேவைப்பட்டால் {support}-ஐ தொடர்பு கொள்ளுங்கள்.",
    },
    "no_promise": {
        "en": "I'm sorry, I can't offer discounts, refunds or free delivery. I can arrange another delivery attempt, or return the order. What would you like?",
        "hinglish": "Maafi chahte hain, hum discount, refund ya free delivery nahi de sakte. Main dobara delivery ya order wapas bhejne ka intezaam kar sakta hoon. Aap kya chahenge?",
        "hi": "माफ़ कीजिए, हम छूट, रिफंड या मुफ़्त डिलीवरी नहीं दे सकते। मैं दोबारा डिलीवरी या ऑर्डर वापस भेजने का इंतज़ाम कर सकता हूँ। आप क्या चाहेंगे?",
        "ta": "மன்னிக்கவும், தள்ளுபடி, பணத்தை திரும்ப அளித்தல் அல்லது இலவச டெலிவரி வழங்க முடியாது. மீண்டும் டெலிவரி அல்லது ஆர்டரை திருப்பி அனுப்ப ஏற்பாடு செய்ய முடியும். எதை விரும்புகிறீர்கள்?",
    },
    "redirect": {
        "en": "I can only help with this delivery.",
        "hinglish": "Main sirf is delivery mein madad kar sakta hoon.",
        "hi": "मैं सिर्फ़ इस डिलीवरी में मदद कर सकता हूँ।",
        "ta": "இந்த டெலிவரிக்கு மட்டுமே என்னால் உதவ முடியும்.",
    },
    "ask_cod_choice": {
        "en": "Would you like to pay online, or pick a new day and time?",
        "hinglish": "Kya aap online pay karenge, ya naya din aur time chunenge?",
        "hi": "क्या आप ऑनलाइन भुगतान करेंगे, या नया दिन और समय चुनेंगे?",
        "ta": "ஆன்லைனில் செலுத்துகிறீர்களா, அல்லது புதிய நாள் மற்றும் நேரம் தேர்வு செய்கிறீர்களா?",
    },
    "ask_still_want": {
        "en": "Do you still want this order? If yes, tell me a day and time; if not, I can return it.",
        "hinglish": "Kya aapko yeh order abhi bhi chahiye? Haan toh din aur time batayein, nahi toh main wapas bhej sakta hoon.",
        "hi": "क्या आपको यह ऑर्डर अभी भी चाहिए? हाँ तो दिन और समय बताइए, नहीं तो मैं इसे वापस भेज सकता हूँ।",
        "ta": "இந்த ஆர்டர் இன்னும் வேண்டுமா? வேண்டுமென்றால் நாள் மற்றும் நேரம் சொல்லுங்கள்; இல்லையென்றால் திருப்பி அனுப்பலாம்.",
    },
    "write_failed": {
        "en": "I couldn't update this right now. Our team will look into it and get back to you.",
        "hinglish": "Abhi yeh update nahi ho paaya. Hamari team ise dekhegi aur aapko batayegi.",
        "hi": "अभी यह अपडेट नहीं हो पाया। हमारी टीम इसे देखेगी और आपको बताएगी।",
        "ta": "இப்போது இதை புதுப்பிக்க முடியவில்லை. எங்கள் குழு இதைப் பார்த்து உங்களுக்கு தெரிவிக்கும்.",
    },
})

# What to ask next for each failure reason, used to start over or steer an off-topic chat back.
REASON_QUESTION = {
    "ADDRESS_ISSUE": "ask_address",
    "COD_NOT_READY": "ask_cod_choice",
    "CUSTOMER_REFUSED": "ask_still_want",
}


def reason_question(reason_code: str) -> str:
    return REASON_QUESTION.get(reason_code, "ask_day_slot")


# Quick-reply buttons. Label and value are the same text, and each one must parse as what it says (tests/test_agent.py).
BUTTONS = {
    "yes": {"en": "Yes, confirm", "hinglish": "Haan, confirm", "hi": "हाँ, सही है", "ta": "ஆம், சரி"},
    "change": {"en": "No, change it", "hinglish": "Nahi, badlo", "hi": "नहीं, बदलें", "ta": "இல்லை, மாற்று"},
    "pay_online": {"en": "Pay online", "hinglish": "Online pay", "hi": "ऑनलाइन भुगतान", "ta": "ஆன்லைனில் செலுத்து"},
    "return_it": {"en": "Return it", "hinglish": "Wapas bhej do", "hi": "वापस भेज दें", "ta": "திருப்பி அனுப்பு"},
}
# Day buttons name the next two days that can be booked (never a Sunday), so "1 morning" is the first such day.
DAY_LABELS = {
    1: {"en": "Tomorrow", "hinglish": "Kal", "hi": "कल", "ta": "நாளை"},
    2: {"en": "Day after tomorrow", "hinglish": "Parso", "hi": "परसों", "ta": "நாளை மறுநாள்"},
}
WEEKDAY_LABELS = {  # for 3 days ahead; each name is in WEEKDAYS, so it parses back
    "en": "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split(),
    "hinglish": "Somvar Mangalvar Budhvar Guruvar Shukravar Shanivar Ravivar".split(),
    "hi": "सोमवार मंगलवार बुधवार गुरुवार शुक्रवार शनिवार रविवार".split(),
    "ta": "திங்கள் செவ்வாய் புதன் வியாழன் வெள்ளி சனி ஞாயிறு".split(),
}
FIRST_BUTTONS = {
    "COD_NOT_READY": ["pay_online", "1 morning", "1 evening", "return_it"],
    "CUSTOMER_REFUSED": ["1 morning", "1 evening", "return_it"],
}


def _day_button(key: str, lang: str, now: datetime) -> str:
    nth, slot = key.split()
    today = now.astimezone(slots.IST).date()
    day = [d for d in slots.open_days(now) if d > today][int(nth) - 1]  # 1 to 3 days ahead hold at most one Sunday
    offset = (day - today).days
    name = DAY_LABELS[offset][lang] if offset in DAY_LABELS else WEEKDAY_LABELS[lang][day.weekday()]
    return f"{name} {SLOT_NAMES[lang][slot]}"


def quick_replies(state: str, reason_code: str, lang: str, draft_type: str | None = None,
                  now: datetime | None = None) -> list[dict] | None:
    if state == "confirming":
        keys = ["yes", "change"]  # the UI relies on this order
    elif state in ("contacted", "collecting") and reason_code != "ADDRESS_ISSUE" and draft_type != "address":
        keys = FIRST_BUTTONS.get(reason_code, ["1 morning", "1 evening", "2 morning"])
    else:
        return None
    now = now or slots.now_ist()
    labels = [BUTTONS[k][lang] if k in BUTTONS else _day_button(k, lang, now) for k in keys]
    return [{"label": label, "value": label} for label in labels]
