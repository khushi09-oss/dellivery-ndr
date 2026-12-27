// What the mock assistant says, and how it reads a reply. Openers are the backend's own (app/agent.py).
import type { Lang, Pending, QuickReply, ReasonCode } from "../api";

export const OPENERS: Record<ReasonCode, Record<Lang, string>> = {
  CUSTOMER_NOT_REACHABLE: {
    en: "Hi {name}, this is Dellivery about your {brand} order. Our courier could not reach you. When should we try again? Today, tomorrow or day after; morning, afternoon or evening?",
    hinglish: "Namaste {name}, Dellivery se aapke {brand} order ke baare mein. Courier aap tak nahi pahunch paaya. Dobara kab bhejein? Aaj, kal ya parso; subah, dopahar ya shaam?",
    hi: "नमस्ते {name}, आपके {brand} ऑर्डर के बारे में Dellivery से संदेश। कूरियर आप तक नहीं पहुँच पाया। दोबारा कब भेजें? आज, कल या परसों; सुबह, दोपहर या शाम?",
    ta: "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் பற்றி Dellivery-யிலிருந்து. கூரியர் உங்களை அணுக முடியவில்லை. மீண்டும் எப்போது கொண்டு வரலாம்? இன்று, நாளை அல்லது நாளை மறுநாள்; காலை, மதியம் அல்லது மாலை?",
  },
  FUTURE_DELIVERY_REQUESTED: {
    en: "Hi {name}, this is Dellivery about your {brand} order. You asked us to come later. Which day and time suits you? Today, tomorrow or day after; morning, afternoon or evening?",
    hinglish: "Namaste {name}, Dellivery se aapke {brand} order ke baare mein. Aapne baad mein aane ko kaha tha. Kaunsa din aur time theek rahega? Aaj, kal ya parso; subah, dopahar ya shaam?",
    hi: "नमस्ते {name}, आपके {brand} ऑर्डर के बारे में Dellivery से संदेश। आपने बाद में आने को कहा था। कौन सा दिन और समय ठीक रहेगा? आज, कल या परसों; सुबह, दोपहर या शाम?",
    ta: "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் பற்றி Dellivery-யிலிருந்து. பின்னர் வரச் சொன்னீர்கள். எந்த நாள், எந்த நேரம் வசதி? இன்று, நாளை அல்லது நாளை மறுநாள்; காலை, மதியம் அல்லது மாலை?",
  },
  ADDRESS_ISSUE: {
    en: "Hi {name}, this is Dellivery about your {brand} order. Our courier could not find your address. Please send your house number, street, a landmark and the 6-digit pincode.",
    hinglish: "Namaste {name}, Dellivery se aapke {brand} order ke baare mein. Courier aapka address nahi dhoondh paaya. Kripya house number, street, landmark aur 6-digit pincode bhejein.",
    hi: "नमस्ते {name}, आपके {brand} ऑर्डर के बारे में Dellivery से संदेश। कूरियर आपका पता नहीं ढूँढ पाया। कृपया मकान नंबर, गली, कोई लैंडमार्क और 6 अंकों का पिनकोड भेजें।",
    ta: "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் பற்றி Dellivery-யிலிருந்து. கூரியரால் உங்கள் முகவரியைக் கண்டுபிடிக்க முடியவில்லை. வீட்டு எண், தெரு, அருகிலுள்ள அடையாளம் மற்றும் 6 இலக்க பின்கோடு அனுப்புங்கள்.",
  },
  COD_NOT_READY: {
    en: "Hi {name}, this is Dellivery about your {brand} order. Cash was not ready at delivery. Would you like to pay online instead, or pick a new day and time?",
    hinglish: "Namaste {name}, Dellivery se aapke {brand} order ke baare mein. Delivery ke time cash ready nahi tha. Kya aap online pay karna chahenge, ya naya din aur time chunenge?",
    hi: "नमस्ते {name}, आपके {brand} ऑर्डर के बारे में Dellivery से संदेश। डिलीवरी के समय नकद तैयार नहीं था। क्या आप ऑनलाइन भुगतान करना चाहेंगे, या नया दिन और समय चुनेंगे?",
    ta: "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் பற்றி Dellivery-யிலிருந்து. டெலிவரியின் போது பணம் தயாராக இல்லை. ஆன்லைனில் செலுத்த விரும்புகிறீர்களா, அல்லது புதிய நாள் மற்றும் நேரம் தேர்வு செய்கிறீர்களா?",
  },
  CUSTOMER_REFUSED: {
    en: "Hi {name}, this is Dellivery about your {brand} order. It was marked as refused. Do you still want it? If yes, tell us a day and time.",
    hinglish: "Namaste {name}, Dellivery se aapke {brand} order ke baare mein. Yeh refused mark hua hai. Kya aapko abhi bhi chahiye? Haan toh din aur time batayein.",
    hi: "नमस्ते {name}, आपके {brand} ऑर्डर के बारे में Dellivery से संदेश। इसे लेने से मना किया गया दर्ज है। क्या आपको अभी भी चाहिए? हाँ तो दिन और समय बताइए।",
    ta: "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் பற்றி Dellivery-யிலிருந்து. இது மறுக்கப்பட்டதாக பதிவாகியுள்ளது. இன்னும் வேண்டுமா? வேண்டுமென்றால் நாள் மற்றும் நேரம் சொல்லுங்கள்.",
  },
};

const LINES: Record<string, Record<Lang, string>> = {
  askSlot: { en: "Sure. Morning, afternoon or evening?", hinglish: "Theek hai. Subah, dopahar ya shaam?", hi: "ठीक है। सुबह, दोपहर या शाम?", ta: "சரி. காலை, மதியம் அல்லது மாலை?" },
  askDay: { en: "Sure. Which day: today, tomorrow or day after?", hinglish: "Theek hai. Kaunsa din: aaj, kal ya parso?", hi: "ठीक है। कौन सा दिन: आज, कल या परसों?", ta: "சரி. எந்த நாள்: இன்று, நாளை அல்லது நாளை மறுநாள்?" },
  again: { en: "No problem. What would you like instead?", hinglish: "Koi baat nahi. Kya badalna hai?", hi: "कोई बात नहीं। क्या बदलना है?", ta: "பரவாயில்லை. என்ன மாற்ற வேண்டும்?" },
  unclear: { en: "Sorry, I didn’t get that. You can tap one of these, or tell me a day and time.", hinglish: "Maaf kijiye, samajh nahi aaya. Neeche se chunein, ya din aur time batayein.", hi: "माफ़ कीजिए, समझ नहीं आया। नीचे से चुनें, या दिन और समय बताएँ।", ta: "மன்னிக்கவும், புரியவில்லை. கீழே ஒன்றைத் தேர்வு செய்யுங்கள், அல்லது நாள் மற்றும் நேரம் சொல்லுங்கள்." },
  badPin: { en: "We don’t deliver to pincode {pin}. Please check it and send the correct pincode.", hinglish: "Pincode {pin} par hum delivery nahi karte. Kripya check karke sahi pincode bhejein.", hi: "पिनकोड {pin} पर हम डिलीवरी नहीं करते। कृपया जाँच कर सही पिनकोड भेजें।", ta: "பின்கோடு {pin}-க்கு நாங்கள் டெலிவரி செய்வதில்லை. சரிபார்த்து சரியான பின்கோடை அனுப்புங்கள்." },
  badPinAgain: { en: "We don’t deliver to pincode {pin} either. Send another pincode, or reply “return it” and we will send the order back.", hinglish: "Pincode {pin} par bhi hum delivery nahi karte. Doosra pincode bhejein, ya “wapas bhej do” likhein, hum order wapas bhej denge.", hi: "पिनकोड {pin} पर भी हम डिलीवरी नहीं करते। दूसरा पिनकोड भेजें, या “वापस भेज दो” लिखें, हम ऑर्डर वापस भेज देंगे।", ta: "பின்கோடு {pin}-க்கும் நாங்கள் டெலிவரி செய்வதில்லை. வேறு பின்கோடை அனுப்புங்கள், அல்லது “திருப்பி அனுப்புங்கள்” என்று பதில் அனுப்பினால் ஆர்டரைத் திருப்பி அனுப்புவோம்." },
  stopped: { en: "Done. You won’t get any more messages from us about this order.", hinglish: "Theek hai. Is order ke baare mein ab koi message nahi aayega.", hi: "ठीक है। इस ऑर्डर के बारे में अब कोई संदेश नहीं आएगा।", ta: "சரி. இந்த ஆர்டர் பற்றி இனி செய்திகள் வராது." },
  confirmAsk: { en: "Here’s what I have. Shall I confirm?", hinglish: "Yeh details sahi hain? Confirm karun?", hi: "ये जानकारी सही है? पक्का कर दूँ?", ta: "இந்த விவரங்கள் சரியா? உறுதி செய்யட்டுமா?" },
  yes: { en: "Yes, confirm", hinglish: "Haan, confirm", hi: "हाँ, सही है", ta: "ஆம், சரி" },
  change: { en: "No, change it", hinglish: "Nahi, badlo", hi: "नहीं, बदलें", ta: "இல்லை, மாற்று" },
  morning: { en: "Morning", hinglish: "Subah", hi: "सुबह", ta: "காலை" },
  afternoon: { en: "Afternoon", hinglish: "Dopahar", hi: "दोपहर", ta: "மதியம்" },
  evening: { en: "Evening", hinglish: "Shaam", hi: "शाम", ta: "மாலை" },
  today: { en: "Today", hinglish: "Aaj", hi: "आज", ta: "இன்று" },
  tomorrow: { en: "Tomorrow", hinglish: "Kal", hi: "कल", ta: "நாளை" },
  dayAfter: { en: "Day after", hinglish: "Parso", hi: "परसों", ta: "நாளை மறுநாள்" },
  dayAfterTmr: { en: "Day after tomorrow", hinglish: "Parso", hi: "परसों", ta: "நாளை மறுநாள்" },
  noSunday: { en: "We don’t deliver on Sundays. Please pick another day.", hinglish: "Sunday ko delivery nahi hoti. Koi aur din chunein.", hi: "रविवार को डिलीवरी नहीं होती। कोई और दिन चुनें।", ta: "ஞாயிறு அன்று டெலிவரி இல்லை. வேறு நாளைத் தேர்வு செய்யுங்கள்." },
  payOnline: { en: "Pay online", hinglish: "Online pay", hi: "ऑनलाइन भुगतान", ta: "ஆன்லைனில் செலுத்து" },
  returnIt: { en: "Return it", hinglish: "Wapas bhej do", hi: "वापस भेज दें", ta: "திருப்பி அனுப்பு" },
  doneReattempt: { en: "Done. We’ll come on {date}, {slot}. Please keep {cod} cash ready.", hinglish: "Ho gaya. {date}, {slot} aayenge. {cod} cash ready rakhiyega.", hi: "हो गया। {date}, {slot} आएँगे। {cod} नकद तैयार रखें।", ta: "முடிந்தது. {date}, {slot} வருவோம். {cod} பணம் தயாராக வைத்திருங்கள்." },
  doneAddress: { en: "Done. The courier has your new address and will try again.", hinglish: "Ho gaya. Courier ke paas naya address hai, woh dobara aayega.", hi: "हो गया। कूरियर के पास नया पता है, वह फिर से आएगा।", ta: "முடிந்தது. கூரியருக்கு புதிய முகவரி கிடைத்தது, மீண்டும் வருவார்." },
  donePrepaid: { en: "Done. You’ll get a payment link by SMS.", hinglish: "Ho gaya. Payment link SMS par aa jayega.", hi: "हो गया। भुगतान का लिंक SMS से आ जाएगा।", ta: "முடிந்தது. கட்டண இணைப்பு SMS-ல் வரும்." },
  doneRto: { en: "Okay. We’ll return it to the seller.", hinglish: "Theek hai. Hum ise seller ko wapas bhej denge.", hi: "ठीक है। हम इसे विक्रेता को वापस भेज देंगे।", ta: "சரி. இதை விற்பனையாளருக்கு திருப்பி அனுப்புவோம்." },
};

export const T = (L: Lang, key: string, vars: Record<string, string> = {}) =>
  Object.entries(vars).reduce((s, [k, v]) => s.replace(`{${k}}`, v), LINES[key]?.[L] ?? LINES[key]?.en ?? key);

const q = (L: Lang, key: string): QuickReply => ({ label: T(L, key), value: T(L, key) });
const qt = (text: string): QuickReply => ({ label: text, value: text });
export const yesNo = (L: Lang) => [q(L, "yes"), q(L, "change")];

/** Today in IST plus n days, as YYYY-MM-DD. `now` is only moved by the check. */
const ist = (n: number, now = Date.now()) => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date(now + n * 86_400_000));
export const weekday = (ymd: string) => new Date(`${ymd}T00:00:00Z`).getUTCDay();
const WEEKDAYS: Record<Lang, string[]> = {
  en: ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"],
  hinglish: ["Ravivar", "Somvar", "Mangalvar", "Budhvar", "Guruvar", "Shukravar", "Shanivar"],
  hi: ["रविवार", "सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार"],
  ta: ["ஞாயிறு", "திங்கள்", "செவ்வாய்", "புதன்", "வியாழன்", "வெள்ளி", "சனி"],
};
/** Like the server: the next 2 days that can be booked, 1 to 3 days ahead, never a Sunday. */
export const bookable = (now = Date.now()) => [1, 2, 3].filter((n) => weekday(ist(n, now)) !== 0).slice(0, 2);
const dayWord = (L: Lang, n: number, now = Date.now()) => n === 1 ? T(L, "tomorrow") : n === 2 ? T(L, "dayAfterTmr") : WEEKDAYS[L][weekday(ist(n, now))];
export const dayChips = (L: Lang, now = Date.now()) => bookable(now).map((n) => qt(dayWord(L, n, now)));

// like the server (agent.PIN_CITY): a few big cities we know for sure from the pincode
const PIN_CITY: Record<string, string> = { "110": "Delhi", "4000": "Mumbai", "4001": "Mumbai", "560": "Bengaluru", "600": "Chennai", "700": "Kolkata", "500": "Hyderabad", "380": "Ahmedabad" };
export const cityOf = (pin: string) => PIN_CITY[pin.slice(0, 4)] ?? PIN_CITY[pin.slice(0, 3)] ?? "";

export function chips(L: Lang, reason: ReasonCode, now = Date.now()): QuickReply[] | null {
  if (reason === "ADDRESS_ISSUE") return null;
  const [d1, d2] = bookable(now).map((n) => dayWord(L, n, now));
  const at = (day: string, slot: "morning" | "evening") => qt(`${day} ${T(L, slot).toLowerCase()}`);
  if (reason === "COD_NOT_READY") return [q(L, "payOnline"), at(d1, "morning"), at(d1, "evening"), q(L, "returnIt")];
  const days = [at(d1, "morning"), at(d1, "evening"), at(d2, "morning")];
  return reason === "CUSTOMER_REFUSED" ? [...days.slice(0, 2), q(L, "returnIt")] : days;
}

const has = (t: string, words: string[]) => words.some((w) => t.includes(w));

export function parse(raw: string, now = Date.now()) {
  const t = raw.toLowerCase().replace(/[.,!?।]/g, " ").replace(/\s+/g, " ").trim();
  const pin = raw.match(/(?<!\d)\d{6}(?!\d)/)?.[0];
  const dayAfter = has(t, ["day after", "parso", "parson", "परसों", "நாளை மறுநாள்", "மறுநாள்"]);
  // a weekday name means its next date, 1 to 7 days ahead
  const wd = [0, 1, 2, 3, 4, 5, 6].find((d) => (["en", "hinglish", "hi", "ta"] as const).some((L) => t.includes(WEEKDAYS[L][d].toLowerCase())));
  const named = wd === undefined ? undefined : ist([1, 2, 3, 4, 5, 6, 7].find((n) => weekday(ist(n, now)) === wd)!, now);
  return {
    stop: /^(stop|unsubscribe|band karo|रोकें|बंद करो|நிறுத்து)$/.test(t),
    // \b only knows ASCII letters, so Hindi and Tamil words are matched by prefix
    yes: /^(yes|y|ok|okay|haan|han|ha|sahi|correct|confirm)\b/.test(t) || ["हाँ", "हां", "ஆம்", "சரி"].some((w) => t.startsWith(w)) || has(t, ["yes", "haan"]),
    no: /^(no|change|badlo|nahi)\b/.test(t) || ["नहीं", "बदल", "இல்லை", "மாற்று"].some((w) => t.startsWith(w)),
    newDay: has(t, ["pick a new day", "new day", "naya din", "नया दिन", "புதிய நாள்"]),
    prepaid: has(t, ["pay online", "online", "prepaid", "upi", "ऑनलाइन", "ஆன்லைன", "செலுத்து"]),
    rto: has(t, ["return", "wapas", "वापस", "திருப்பி", "cancel", "don't want", "nahi chahiye", "नहीं चाहिए", "வேண்டாம்"]),
    date: named ?? (dayAfter ? ist(2, now) : has(t, ["tomorrow", "tmrw", "kal", "कल", "நாளை"]) ? ist(1, now) : has(t, ["today", "aaj", "आज", "இன்று"]) ? ist(0, now) : undefined),    slot: has(t, ["morning", "subah", "सुबह", "காலை"]) ? ("morning" as const)
      : has(t, ["afternoon", "dopahar", "दोपहर", "மதியம்"]) ? ("afternoon" as const)
      : has(t, ["evening", "shaam", "sham", "शाम", "மாலை", "night", "raat", "रात"]) ? ("evening" as const) : undefined,
    pincode: pin,
    rest: pin ? raw.replace(pin, "").replace(/\s*,?\s*(pincode|pin)\s*[:\-]?\s*$/i, "").trim().replace(/,\s*$/, "") : undefined,
    landmark: raw.match(/(?:near|opp(?:osite)?|पास|அருகில்)\s+([^,]+)/i)?.[1],
  };
}

export function pendingIntent(p: Pending): string {
  if (!p) return "";
  if (p.type === "reattempt") return `Re-attempt: ${p.date}, ${p.slot}`;
  if (p.type === "address") return `Address update, pincode ${p.pincode}`;
  if (p.type === "prepaid") return "Switch to prepaid";
  return "Return to seller";
}

export function doneText(L: Lang, p: Pending, cod: number): string {
  if (p?.type === "reattempt") {
    const date = new Intl.DateTimeFormat(L === "hi" ? "hi-IN" : L === "ta" ? "ta-IN" : "en-IN", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" }).format(new Date(`${p.date}T00:00:00Z`));
    return T(L, "doneReattempt", { date, slot: T(L, p.slot).toLowerCase(), cod: `₹${cod.toLocaleString("en-IN")}` });
  }
  return T(L, p?.type === "address" ? "doneAddress" : p?.type === "prepaid" ? "donePrepaid" : "doneRto");
}
