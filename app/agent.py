"""Understanding customer replies with local rules, and the agent's replies in four languages.

Rules run on our server, so phone numbers and addresses never leave it. A model may later handle what the
rules cannot; its output will still be checked by code.
"""
import re
from datetime import date

LANGS = ("en", "hinglish", "hi", "ta")
FROM_TMS = {"en": "en", "hi": "hi", "ta": "ta"}  # TMS preferred_language -> chat language

# Longest phrases first: "day after tomorrow" contains "tomorrow", "நாளை மறுநாள்" contains "நாளை".
DAY_WORDS = [
    (2, ["day after tomorrow", "day after", "parso", "parson", "परसों", "நாளை மறுநாள்", "நாளை மறுதினம்"]),
    (1, ["tomorrow", "tmrw", "tmr", "kal", "कल", "நாளை"]),
    (0, ["today", "aaj", "आज", "இன்று"]),
]
SLOT_WORDS = {
    "morning": ["morning", "subah", "subha", "सुबह", "காலை"],
    "afternoon": ["afternoon", "dopahar", "dopehar", "दोपहर", "மதியம்"],
    "evening": ["evening", "shaam", "sham", "शाम", "மாலை"],
}
YES = ["yes", "yeah", "yep", "haan", "han", "ha", "haa", "ok", "okay", "correct", "sahi", "theek", "confirm",
       "हाँ", "हां", "सही", "ठीक", "ஆம்", "ஆமா", "சரி"]
NO = ["no", "nope", "nahi", "nahin", "galat", "wrong", "नहीं", "नही", "गलत", "இல்லை", "வேண்டாம்"]
HINGLISH = {"hai", "hain", "nahi", "nahin", "haan", "kal", "parso", "aaj", "subah", "shaam", "dopahar", "theek",
            "sahi", "karo", "kar", "bhej", "bhejo", "ghar", "mein", "main", "mujhe", "mera", "meri", "aap", "ji",
            "tha", "thi", "ko", "ka", "ki", "se", "wala", "chahiye", "galat", "paas", "bhai"}


def _has(text: str, word: str) -> bool:
    if word.isascii():  # whole words only, so "kal" does not match "Kalyan"
        return re.search(rf"\b{re.escape(word)}\b", text) is not None
    return word in text  # Devanagari/Tamil: vowel signs break \b, so match the phrase as written


def parse_day_slot(text: str) -> tuple[int | None, str | None]:
    t = text.lower()
    day = next((offset for offset, words in DAY_WORDS if any(_has(t, w) for w in words)), None)
    slot = next((s for s, words in SLOT_WORDS.items() if any(_has(t, w) for w in words)), None)
    return day, slot


def yes_no(text: str) -> str | None:
    t = text.lower()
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
