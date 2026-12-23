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
  badPin: { en: "We don’t deliver to pincode {pin}. Please send the correct pincode.", hinglish: "Pincode {pin} par delivery nahi hoti. Sahi pincode bhejein.", hi: "पिनकोड {pin} पर डिलीवरी नहीं होती। सही पिनकोड भेजें।", ta: "{pin} பின்கோடுக்கு டெலிவரி இல்லை. சரியான பின்கோடை அனுப்புங்கள்." },
  stopped: { en: "Done. You won’t get any more messages from us about this order.", hinglish: "Theek hai. Is order ke baare mein ab koi message nahi aayega.", hi: "ठीक है। इस ऑर्डर के बारे में अब कोई संदेश नहीं आएगा।", ta: "சரி. இந்த ஆர்டர் பற்றி இனி செய்திகள் வராது." },
  yes: { en: "Yes, confirm", hinglish: "Haan, confirm", hi: "हाँ, सही है", ta: "ஆம், சரி" },
  change: { en: "Change", hinglish: "Badlo", hi: "बदलें", ta: "மாற்று" },
  morning: { en: "Morning", hinglish: "Subah", hi: "सुबह", ta: "காலை" },
  afternoon: { en: "Afternoon", hinglish: "Dopahar", hi: "दोपहर", ta: "மதியம்" },
  evening: { en: "Evening", hinglish: "Shaam", hi: "शाम", ta: "மாலை" },
  today: { en: "Today", hinglish: "Aaj", hi: "आज", ta: "இன்று" },
  tomorrow: { en: "Tomorrow", hinglish: "Kal", hi: "कल", ta: "நாளை" },
  dayAfter: { en: "Day after", hinglish: "Parso", hi: "परसों", ta: "நாளை மறுநாள்" },
  tmrMorning: { en: "Tomorrow morning", hinglish: "Kal subah", hi: "कल सुबह", ta: "நாளை காலை" },
  tmrEvening: { en: "Tomorrow evening", hinglish: "Kal shaam", hi: "कल शाम", ta: "நாளை மாலை" },
  dayAfterMorning: { en: "Day after, morning", hinglish: "Parso subah", hi: "परसों सुबह", ta: "நாளை மறுநாள் காலை" },
  payOnline: { en: "Pay online", hinglish: "Online pay", hi: "ऑनलाइन भुगतान", ta: "ஆன்லைனில் செலுத்து" },
  newDay: { en: "Pick a new day", hinglish: "Naya din chunein", hi: "नया दिन चुनें", ta: "புதிய நாள்" },
  returnIt: { en: "Return it", hinglish: "Wapas bhej do", hi: "वापस भेज दें", ta: "திருப்பி அனுப்பு" },
  doneReattempt: { en: "Done. We’ll come on {date}, {slot}. Please keep {cod} cash ready.", hinglish: "Ho gaya. {date}, {slot} aayenge. {cod} cash ready rakhiyega.", hi: "हो गया। {date}, {slot} आएँगे। {cod} नकद तैयार रखें।", ta: "முடிந்தது. {date}, {slot} வருவோம். {cod} பணம் தயாராக வைத்திருங்கள்." },
  doneAddress: { en: "Done. The courier has your new address and will try again.", hinglish: "Ho gaya. Courier ke paas naya address hai, woh dobara aayega.", hi: "हो गया। कूरियर के पास नया पता है, वह फिर से आएगा।", ta: "முடிந்தது. கூரியருக்கு புதிய முகவரி கிடைத்தது, மீண்டும் வருவார்." },
  donePrepaid: { en: "Done. You’ll get a payment link by SMS.", hinglish: "Ho gaya. Payment link SMS par aa jayega.", hi: "हो गया। भुगतान का लिंक SMS से आ जाएगा।", ta: "முடிந்தது. கட்டண இணைப்பு SMS-ல் வரும்." },
  doneRto: { en: "Okay. We’ll return it to the seller.", hinglish: "Theek hai. Hum ise seller ko wapas bhej denge.", hi: "ठीक है। हम इसे विक्रेता को वापस भेज देंगे।", ta: "சரி. இதை விற்பனையாளருக்கு திருப்பி அனுப்புவோம்." },
};

export const T = (L: Lang, key: string, vars: Record<string, string> = {}) =>
  Object.entries(vars).reduce((s, [k, v]) => s.replace(`{${k}}`, v), LINES[key]?.[L] ?? LINES[key]?.en ?? key);

const q = (L: Lang, key: string): QuickReply => ({ label: T(L, key), value: T(L, key) });
export const yesNo = (L: Lang) => [q(L, "yes"), q(L, "change")];
export function chips(L: Lang, reason: ReasonCode): QuickReply[] | null {
  if (reason === "ADDRESS_ISSUE") return null;
  if (reason === "COD_NOT_READY") return [q(L, "payOnline"), q(L, "newDay"), q(L, "returnIt")];
  const days = [q(L, "tmrMorning"), q(L, "tmrEvening"), q(L, "dayAfterMorning")];
  return reason === "CUSTOMER_REFUSED" ? [...days.slice(0, 2), q(L, "returnIt")] : days;
}

/** Today in IST plus n days, as YYYY-MM-DD. */
const ist = (n: number) => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date(Date.now() + n * 86_400_000));
const has = (t: string, words: string[]) => words.some((w) => t.includes(w));

export function parse(raw: string) {
  const t = raw.toLowerCase().replace(/[.,!?।]/g, " ").replace(/\s+/g, " ").trim();
  const pin = raw.match(/(?<!\d)\d{6}(?!\d)/)?.[0];
  const dayAfter = has(t, ["day after", "parso", "parson", "परसों", "நாளை மறுநாள்", "மறுநாள்"]);
  return {
    stop: /^(stop|unsubscribe|band karo|रोकें|बंद करो|நிறுத்து)$/.test(t),
    // \b only knows ASCII letters, so Hindi and Tamil words are matched by prefix
    yes: /^(yes|y|ok|okay|haan|han|ha|sahi|correct|confirm)\b/.test(t) || ["हाँ", "हां", "ஆம்", "சரி"].some((w) => t.startsWith(w)) || has(t, ["yes", "haan"]),
    no: /^(no|change|badlo|nahi)\b/.test(t) || ["नहीं", "बदल", "இல்லை", "மாற்று"].some((w) => t.startsWith(w)),
    newDay: has(t, ["pick a new day", "new day", "naya din", "नया दिन", "புதிய நாள்"]),
    prepaid: has(t, ["pay online", "online", "prepaid", "upi", "ऑनलाइन", "ஆன்லைன", "செலுத்து"]),
    rto: has(t, ["return", "wapas", "वापस", "திருப்பி", "cancel", "don't want", "nahi chahiye", "नहीं चाहिए", "வேண்டாம்"]),
    date: dayAfter ? ist(2) : has(t, ["tomorrow", "tmrw", "kal", "कल", "நாளை"]) ? ist(1) : has(t, ["today", "aaj", "आज", "இன்று"]) ? ist(0) : undefined,
    slot: has(t, ["morning", "subah", "सुबह", "காலை"]) ? ("morning" as const)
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
