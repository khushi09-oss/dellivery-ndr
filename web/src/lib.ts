import { useEffect, useRef, useSyncExternalStore } from "react";
import type { Lang, ReasonCode, State, AttentionReason } from "./api";

/* ---------- routing: three pages need no router ---------- */
const subscribe = (fn: () => void) => { addEventListener("popstate", fn); return () => removeEventListener("popstate", fn); };
export const usePath = () => useSyncExternalStore(subscribe, () => location.pathname + location.search);
export function navigate(to: string) {
  history.pushState(null, "", to);
  dispatchEvent(new PopStateEvent("popstate"));
}
/** Chats this browser started on the demo page: only those show the demo bar (a real customer never sees console links). */
const DEMO_KEY = "ndr-demo-chats";
const demoIds = (): string[] => { try { return JSON.parse(localStorage.getItem(DEMO_KEY) ?? "[]"); } catch { return []; } };
export const markDemo = (id: string) => { try { localStorage.setItem(DEMO_KEY, JSON.stringify([id, ...demoIds().filter((x) => x !== id)].slice(0, 20))); } catch { /* private mode: no bar, the chat still works */ } };
export const isDemo = (id: string) => demoIds().includes(id);
/** A plain link that navigates in place, and still opens in a new tab with a modifier key. */
export const onLink = (e: React.MouseEvent<HTMLAnchorElement>) => {
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
  e.preventDefault();
  navigate(e.currentTarget.getAttribute("href")!);
};

/* ---------- polling: only while the tab is visible ---------- */
export function usePoll(fn: () => Promise<unknown> | void, ms: number, deps: unknown[]) {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    let timer = 0, alive = true;
    const tick = async () => {
      if (!alive) return;
      if (document.visibilityState === "visible") await Promise.resolve(ref.current()).catch(() => {});
      if (alive) timer = window.setTimeout(tick, ms);
    };
    const wake = () => { if (document.visibilityState === "visible") { clearTimeout(timer); tick(); } };
    tick();
    document.addEventListener("visibilitychange", wake);
    return () => { alive = false; clearTimeout(timer); document.removeEventListener("visibilitychange", wake); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
}

/* ---------- time, always in IST ---------- */
const hm = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: false });
const dayKey = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" });
const dm = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short" });
export const timeOf = (iso: string) => hm.format(new Date(iso));
/** "16:07" today, "20 Dec" before that. */
export const whenOf = (iso: string) => dayKey.format(new Date(iso)) === dayKey.format(new Date()) ? timeOf(iso) : dm.format(new Date(iso));
export const dateLabel = (ymd: string, lang: Lang) =>
  new Intl.DateTimeFormat(lang === "hi" ? "hi-IN" : lang === "ta" ? "ta-IN" : "en-IN", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" }).format(new Date(`${ymd}T00:00:00Z`));
export const count = new Intl.NumberFormat("en-IN").format;
export const inr = (n: number) => `₹${n.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;

/* ---------- names for codes (console, English) ---------- */
export const REASONS: Record<ReasonCode, string> = {
  CUSTOMER_NOT_REACHABLE: "Not reachable",
  FUTURE_DELIVERY_REQUESTED: "Wants a later date",
  ADDRESS_ISSUE: "Address issue",
  COD_NOT_READY: "Cash not ready",
  CUSTOMER_REFUSED: "Refused",
};
export const LANGS: Record<Lang, string> = { en: "English", hinglish: "Hinglish", hi: "Hindi", ta: "Tamil" };
export const STATES: Record<State, string> = {
  contacted: "Waiting for reply", collecting: "Talking", confirming: "Confirming", writing: "Saving to courier",
  resolved: "Resolved", failed: "Courier save unclear", human: "With a person", closed: "Closed", opted_out: "Stopped messages",
};
export const ATTENTION: Record<Exclude<AttentionReason, null>, string> = {
  no_reply: "No reply after reminder", write_unknown: "Courier save unclear", desk_active: "You are handling this",
  change_requested: "Wants to change a finished update",
};

/* ---------- the chat's own words, per language ---------- */
type Words = {
  title: string; help: string; placeholder: string; send: string; confirm: string; working: string; done: string;
  desk: string; deskJoined: string; stopped: string; closed: string; offline: string; notSent: string;
  goneTitle: string; goneBody: string; missingTitle: string; missingBody: string; retry: string; serverBusy: string; viewOnly: string; tooMany: string;
  returnLine: string; payWay: string; fields: Record<string, string>; slots: Record<string, string>;
};
export const WORDS: Record<Lang, Words> = {
  en: {
    title: "Your {brand} delivery", help: "Dellivery delivery help", placeholder: "Message", send: "Send", confirm: "Shall I confirm this?", working: "Updating the courier",
    done: "Done", desk: "Dellivery desk", deskJoined: "A Dellivery desk agent has joined", stopped: "You’ve stopped messages for this order.",
    closed: "This chat has ended.", offline: "No connection. We’ll send it when you’re back online.", notSent: "Not sent yet",
    goneTitle: "This chat has closed", goneBody: "Your delivery is already sorted. If something is still wrong, reply to the courier’s SMS and we’ll open a new chat.",
    missingTitle: "We couldn’t find this chat", missingBody: "Open the link from your latest message again. It ends with your order number.", retry: "Try again", serverBusy: "Couldn’t send that just now. Please try again in a minute.", viewOnly: "This is a test chat. You can read it, but not reply.", tooMany: "This chat has reached its message limit.",
    returnLine: "Return to seller",
    payWay: "UPI or card",
    fields: { date: "Day", slot: "Time", address: "Address", landmark: "Landmark", pincode: "Pincode", payment: "Payment", amount: "Amount", rto: "Next" },
    slots: { morning: "Morning", afternoon: "Afternoon", evening: "Evening" },
  },
  hinglish: {
    title: "Aapki {brand} delivery", help: "Dellivery delivery help", placeholder: "Message likhein", send: "Bhejein", confirm: "Yeh confirm kar doon?", working: "Courier ko update kar rahe hain",
    done: "Ho gaya", desk: "Dellivery desk", deskJoined: "Dellivery desk se koi jud gaya hai", stopped: "Is order ke messages band ho gaye hain.",
    closed: "Yeh chat khatam ho gayi hai.", offline: "Connection nahi hai. Wapas aate hi bhej denge.", notSent: "Abhi nahi gaya",
    goneTitle: "Yeh chat band ho gayi hai", goneBody: "Aapki delivery sort ho chuki hai. Kuch aur dikkat ho toh courier ke SMS ka reply karein.",
    missingTitle: "Yeh chat nahi mili", missingBody: "Apne latest message wala link dobara kholiye.", retry: "Phir se try karein", serverBusy: "Abhi bhej nahi paaye. Ek minute baad phir try karein.", viewOnly: "Yeh test chat hai. Aap padh sakte hain, reply nahi kar sakte.", tooMany: "Is chat mein messages ki limit poori ho gayi hai.",
    returnLine: "Seller ko wapas",
    payWay: "UPI ya card",
    fields: { date: "Din", slot: "Samay", address: "Address", landmark: "Landmark", pincode: "Pincode", payment: "Payment", amount: "Amount", rto: "Aage" },
    slots: { morning: "Subah", afternoon: "Dopahar", evening: "Shaam" },
  },
  hi: {
    title: "आपकी {brand} डिलीवरी", help: "Dellivery डिलीवरी सहायता", placeholder: "संदेश लिखें", send: "भेजें", confirm: "क्या मैं इसकी पुष्टि करूँ?", working: "कूरियर को अपडेट कर रहे हैं",
    done: "हो गया", desk: "Dellivery डेस्क", deskJoined: "Dellivery डेस्क से कोई जुड़ गया है", stopped: "इस ऑर्डर के संदेश बंद हो गए हैं।",
    closed: "यह चैट समाप्त हो गई है।", offline: "कनेक्शन नहीं है। वापस आते ही भेज देंगे।", notSent: "अभी नहीं गया",
    goneTitle: "यह चैट बंद हो गई है", goneBody: "आपकी डिलीवरी तय हो चुकी है। कोई और दिक्कत हो तो कूरियर के SMS का जवाब दें।",
    missingTitle: "यह चैट नहीं मिली", missingBody: "अपने नए संदेश वाला लिंक फिर से खोलें।", retry: "फिर से कोशिश करें", serverBusy: "अभी भेज नहीं पाए। एक मिनट बाद फिर कोशिश करें।", viewOnly: "यह एक टेस्ट चैट है। आप इसे पढ़ सकते हैं, जवाब नहीं दे सकते।", tooMany: "इस चैट में संदेशों की सीमा पूरी हो गई है।",
    returnLine: "विक्रेता को वापस",
    payWay: "UPI या कार्ड",
    fields: { date: "दिन", slot: "समय", address: "पता", landmark: "लैंडमार्क", pincode: "पिनकोड", payment: "भुगतान", amount: "राशि", rto: "आगे" },
    slots: { morning: "सुबह", afternoon: "दोपहर", evening: "शाम" },
  },
  ta: {
    title: "உங்கள் {brand} டெலிவரி", help: "Dellivery டெலிவரி உதவி", placeholder: "செய்தி", send: "அனுப்பு", confirm: "இதை உறுதி செய்யட்டுமா?", working: "கூரியருக்கு தெரிவிக்கிறோம்",
    done: "முடிந்தது", desk: "Dellivery உதவி மையம்", deskJoined: "Dellivery உதவி மையத்திலிருந்து ஒருவர் இணைந்துள்ளார்", stopped: "இந்த ஆர்டருக்கான செய்திகள் நிறுத்தப்பட்டன.",
    closed: "இந்த உரையாடல் முடிந்தது.", offline: "இணைப்பு இல்லை. இணைப்பு வந்ததும் அனுப்புவோம்.", notSent: "இன்னும் அனுப்பவில்லை",
    goneTitle: "இந்த உரையாடல் முடிந்தது", goneBody: "உங்கள் டெலிவரி ஏற்கனவே சரிசெய்யப்பட்டது. வேறு பிரச்சினை இருந்தால் கூரியரின் SMS-க்கு பதில் அனுப்புங்கள்.",
    missingTitle: "இந்த உரையாடல் கிடைக்கவில்லை", missingBody: "உங்கள் சமீபத்திய செய்தியில் உள்ள இணைப்பை மீண்டும் திறக்கவும்.", retry: "மீண்டும் முயற்சி", serverBusy: "இப்போது அனுப்ப முடியவில்லை. ஒரு நிமிடம் கழித்து மீண்டும் முயற்சிக்கவும்.", viewOnly: "இது ஒரு சோதனை உரையாடல். படிக்கலாம், பதில் அனுப்ப முடியாது.", tooMany: "இந்த உரையாடலின் செய்தி வரம்பு முடிந்தது.",
    returnLine: "விற்பனையாளருக்கு திருப்பி அனுப்புதல்",
    payWay: "UPI அல்லது கார்டு",
    fields: { date: "நாள்", slot: "நேரம்", address: "முகவரி", landmark: "அடையாளம்", pincode: "பின்கோடு", payment: "கட்டணம்", amount: "தொகை", rto: "அடுத்து" },
    slots: { morning: "காலை", afternoon: "மதியம்", evening: "மாலை" },
  },
};
export const htmlLang = (l: Lang) => (l === "hinglish" ? "hi-Latn" : l);
