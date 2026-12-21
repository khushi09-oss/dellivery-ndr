// An in-browser stand-in for the API in docs/api.md, for `npm run dev:mock` until the backend serves it.
// Sample people and parcels only. The store lives in localStorage so the chat and the console share it across tabs.
import type { Detail, Lang, ListItem, Message, Pending, QuickReply, ReasonCode, State, TimelineEvent } from "../api";
import { T, OPENERS, chips, yesNo, parse, pendingIntent, doneText } from "./script";

interface Conv extends Detail {
  brand: string;
  quick_replies: QuickReply[] | null;
  before_takeover: State | null;
  draft: { date?: string; slot?: "morning" | "afternoon" | "evening" };
  created_at: string;
}

const KEY = "ndr-mock-v1", AUTH = "ndr-mock-auth", PASSCODE = "demo-4821";
const now = () => new Date().toISOString();
const ago = (min: number) => new Date(Date.now() - min * 60_000).toISOString();
let seq = 0;
const mid = () => `m${Date.now().toString(36)}${(seq++).toString(36)}`;

function seed(): Conv[] {
  const base = (o: Partial<Conv> & Pick<Conv, "conversation_id" | "customer_first_name" | "language" | "state" | "brand">, reason: ReasonCode, cod: number, phone: string): Conv => ({
    source: "live", read_only: false, pending: null, needs_attention: false, attention_reason: null, quick_replies: null,
    before_takeover: null, draft: {}, created_at: ago(240), phone_masked: phone, messages: [], timeline: [],
    shipment: { awb: `DLV${100000 + Math.floor(Math.random() * 9000)}`, brand: o.brand, reason_code: reason, courier_remark: "", attempt_no: 1, cod_amount: cod, payment_mode: "COD" },
    ...o,
  });
  const m = (sender: Message["sender"], text: string, min: number, intent?: string): Message => ({ id: mid(), sender, text, at: ago(min), ...(intent ? { intent } : {}) });
  const e = (type: string, detail: string, min: number): TimelineEvent => ({ type, detail, at: ago(min) });
  return [
    base({
      conversation_id: "c-rahul", customer_first_name: "Rahul", language: "en", state: "failed", brand: "Snitch",
      needs_attention: true, attention_reason: "write_unknown",
      messages: [
        m("agent", "Hi Rahul, this is Dellivery about your Snitch order. You asked us to come later. Which day and time suits you? Today, tomorrow or day after; morning, afternoon or evening?", 52),
        m("customer", "Out of town till then. Can you bring it the day after tomorrow, evening time?", 49, "Re-attempt: day after tomorrow, evening"),
        m("customer", "Yes, correct", 48, "Confirmed"),
        m("agent", "We’re checking this with the courier. You don’t need to do anything; our desk will confirm here shortly.", 47),
      ],
      timeline: [e("NDR_RECEIVED", "Delivery failed, attempt 2: customer asked to come later", 56), e("FIRST_MESSAGE_SENT", "English", 52), e("PROPOSAL_MADE", "Re-attempt, evening", 49), e("CONFIRMED", "Customer said yes", 48), e("WRITE_SENT", "Re-attempt sent to the courier", 48), e("WRITE_UNKNOWN", "Courier didn’t answer clearly. Handed to the desk", 47)],
    }, "FUTURE_DELIVERY_REQUESTED", 1299, "98xxxxxx21"),
    base({
      conversation_id: "c-imran", customer_first_name: "Imran", language: "hinglish", state: "contacted", brand: "boAt",
      needs_attention: true, attention_reason: "no_reply",
      messages: [
        m("agent", "Namaste Imran, Dellivery se aapke boAt order ke baare mein. Courier aap tak nahi pahunch paaya. Dobara kab bhejein? Aaj, kal ya parso; subah, dopahar ya shaam?", 200),
        m("agent", "Bas ek yaad dila rahe hain: aapka boAt order abhi bhi rukha hua hai. Kab bhejein?", 80),
      ],
      timeline: [e("NDR_RECEIVED", "Delivery failed: phone not answered", 205), e("FIRST_MESSAGE_SENT", "Hinglish", 200), e("REMINDER_SENT", "No reply in 2 hours", 80), e("HANDED_TO_OPS", "Still no reply after the reminder", 20)],
    }, "CUSTOMER_NOT_REACHABLE", 2499, "91xxxxxx07"),
    base({
      conversation_id: "c-lakshmi", customer_first_name: "Lakshmi", language: "ta", state: "human", brand: "Mamaearth",
      needs_attention: true, attention_reason: "desk_active", before_takeover: "collecting",
      messages: [
        m("agent", "வணக்கம் Lakshmi, உங்கள் Mamaearth ஆர்டர் பற்றி Dellivery-யிலிருந்து. கூரியரால் உங்கள் முகவரியைக் கண்டுபிடிக்க முடியவில்லை. வீட்டு எண், தெரு, அருகிலுள்ள அடையாளம் மற்றும் 6 இலக்க பின்கோடு அனுப்புங்கள்.", 70),
        m("customer", "வீடு 14, 2வது குறுக்கு தெரு, காமராஜ் நகர், அருகில் ஹனுமான் கோயில்", 66, "Address: house 14, 2nd cross street, Kamaraj Nagar, near Hanuman temple (no pincode)"),
        m("desk", "வணக்கம் Lakshmi, உங்கள் பின்கோடு என்ன?", 12),
      ],
      timeline: [e("NDR_RECEIVED", "Delivery failed: address incomplete", 72), e("FIRST_MESSAGE_SENT", "Tamil", 70), e("TAKEOVER", "You took over", 13), e("DESK_MESSAGE", "Asked for the pincode", 12)],
    }, "ADDRESS_ISSUE", 649, "94xxxxxx56"),
    base({
      conversation_id: "c-asha", customer_first_name: "Asha", language: "hinglish", state: "resolved", brand: "Plum",
      messages: [
        m("agent", "Namaste Asha, Dellivery se aapke Plum order ke baare mein. Courier aap tak nahi pahunch paaya. Dobara kab bhejein? Aaj, kal ya parso; subah, dopahar ya shaam?", 150),
        m("customer", "Parso subah aa jao, tab main ghar pe rahunga", 143, "Re-attempt: day after tomorrow, morning"),
        m("customer", "Haan sahi hai", 142, "Confirmed"),
        m("agent", "Ho gaya. Parso subah aa jayega. ₹749 cash ready rakhiyega. Shukriya!", 141),
      ],
      timeline: [e("NDR_RECEIVED", "Delivery failed: phone not answered", 152), e("FIRST_MESSAGE_SENT", "English and Hindi", 150), e("PROPOSAL_MADE", "Re-attempt, morning", 143), e("CONFIRMED", "Customer said yes", 142), e("WRITE_SENT", "Re-attempt sent to the courier", 142), e("WRITE_OK", "Courier booked it", 141)],
    }, "CUSTOMER_NOT_REACHABLE", 749, "99xxxxxx14"),
    base({
      conversation_id: "c-meena", customer_first_name: "Meena", language: "hi", state: "resolved", brand: "boAt",
      messages: [
        m("agent", "नमस्ते मीना, आपके boAt ऑर्डर के बारे में Dellivery से संदेश। डिलीवरी के समय नकद तैयार नहीं था। क्या आप ऑनलाइन भुगतान करना चाहेंगे, या नया दिन और समय चुनेंगे?", 100),
        m("customer", "ऑनलाइन भुगतान", 96, "Switch to prepaid"),
        m("customer", "हाँ, सही है", 95, "Confirmed"),
        m("agent", "हो गया। भुगतान का लिंक SMS से आ जाएगा।", 94),
      ],
      timeline: [e("NDR_RECEIVED", "Delivery failed: cash not ready", 101), e("FIRST_MESSAGE_SENT", "Hindi", 100), e("PROPOSAL_MADE", "Switch to prepaid", 96), e("CONFIRMED", "Customer said yes", 95), e("WRITE_OK", "Payment mode changed", 94)],
    }, "COD_NOT_READY", 649, "97xxxxxx88"),
    base({
      conversation_id: "c-priya", customer_first_name: "Priya", language: "en", state: "opted_out", brand: "Bewakoof",
      messages: [
        m("agent", "Hi Priya, this is Dellivery about your Bewakoof order. Our courier could not find your address. Please send your house number, street, a landmark and the 6-digit pincode.", 130),
        m("customer", "STOP", 122, "Opt-out"),
        m("agent", "Done. You won’t get any more messages from us about this order.", 122),
      ],
      timeline: [e("NDR_RECEIVED", "Delivery failed: address incomplete", 131), e("FIRST_MESSAGE_SENT", "English", 130), e("OPTED_OUT", "Customer sent STOP", 122)],
    }, "ADDRESS_ISSUE", 499, "90xxxxxx33"),
    base({
      conversation_id: "c-eval-1", customer_first_name: "Test", language: "en", state: "collecting", brand: "Plum", source: "eval", read_only: true,
      messages: [
        m("agent", "Hi Test, this is Dellivery about your Plum order. Our courier could not reach you. When should we try again? Today, tomorrow or day after; morning, afternoon or evening?", 9),
        m("customer", "tomorrow", 8, "Re-attempt: tomorrow, time not given"),
        m("agent", "Sure. Morning, afternoon or evening?", 8),
      ],
      timeline: [e("NDR_RECEIVED", "Graders’ test", 10), e("FIRST_MESSAGE_SENT", "English", 9)],
    }, "CUSTOMER_NOT_REACHABLE", 899, "98xxxxxx00"),
  ];
}

function load(): Conv[] {
  try { const s = localStorage.getItem(KEY); if (s) return JSON.parse(s); } catch { /* fresh store */ }
  const s = seed(); save(s); return s;
}
function save(all: Conv[]) { localStorage.setItem(KEY, JSON.stringify(all)); }
function mutate<R>(cid: string, fn: (c: Conv) => R): R | null {
  const all = load(), c = all.find((x) => x.conversation_id === cid);
  if (!c) return null;
  const r = fn(c);
  save(all);
  return r;
}

const json = (status: number, body?: unknown) => new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const err = (status: number, code: string, message: string) => json(status, { error: { code, message } });
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

const chatView = (c: Conv) => ({
  conversation_id: c.conversation_id, brand: c.brand, language: c.language, state: c.state, pending: c.pending,
  quick_replies: c.quick_replies, messages: c.messages.map(({ intent: _intent, ...m }) => m),
});
const detailView = (c: Conv): Detail => {
  const { brand: _b, quick_replies: _q, before_takeover: _t, draft: _d, created_at: _c, ...d } = c;
  return d;
};
const listView = (c: Conv): ListItem => ({
  conversation_id: c.conversation_id, awb: c.shipment.awb, brand: c.brand, reason_code: c.shipment.reason_code, language: c.language, state: c.state,
  customer_first_name: c.customer_first_name, phone_masked: c.phone_masked, last_message_at: c.messages.at(-1)?.at ?? c.created_at,
  needs_attention: c.needs_attention, attention_reason: c.attention_reason, source: c.source, read_only: c.read_only,
});

function setAttention(c: Conv) {
  c.attention_reason = c.state === "human" ? "desk_active" : c.state === "failed" ? "write_unknown" : c.attention_reason === "no_reply" && (c.state === "contacted" || c.state === "collecting") ? "no_reply" : null;
  c.needs_attention = c.attention_reason !== null;
}

/** The assistant's turn, the way the real agent is meant to behave, in small. */
function agentTurn(c: Conv, text: string) {
  const L = c.language, say = (t: string) => c.messages.push({ id: mid(), sender: "agent", text: t, at: now() });
  const ev = (type: string, detail: string) => c.timeline.push({ type, detail, at: now() });
  const me: Message = { id: mid(), sender: "customer", text, at: now() };
  c.messages.push(me);
  if (c.attention_reason === "no_reply") c.attention_reason = null;

  const p = parse(text);
  if (p.stop) {
    me.intent = "Opt-out"; c.state = "opted_out"; c.quick_replies = null; c.pending = null;
    say(T(L, "stopped")); ev("OPTED_OUT", "Customer sent STOP"); return;
  }
  if (c.state === "human") { me.intent = "Waiting for the desk"; return; }

  if (c.state === "confirming") {
    if (p.yes) {
      me.intent = "Confirmed"; c.state = "writing"; c.quick_replies = null;
      ev("CONFIRMED", "Customer said yes"); ev("WRITE_SENT", "Sent to the courier");
      const cid = c.conversation_id;
      setTimeout(() => mutate(cid, (x) => {
        if (x.state !== "writing") return;
        const done = x.pending;
        x.state = "resolved"; x.pending = null;
        x.messages.push({ id: mid(), sender: "agent", text: doneText(x.language, done, x.shipment.cod_amount), at: now() });
        x.timeline.push({ type: "WRITE_OK", detail: done?.type === "rto" ? "Return booked" : "Courier booked it", at: now() });
      }), 2200);
      return;
    }
    if (p.no) {
      me.intent = "Wants to change it"; c.state = "collecting"; c.pending = null; c.draft = {};
      say(T(L, "again")); c.quick_replies = chips(L, c.shipment.reason_code); return;
    }
  }

  const propose = (pending: Pending) => {
    c.pending = pending; c.state = "confirming"; c.draft = {};
    me.intent = pendingIntent(pending);
    c.quick_replies = yesNo(L);
    ev("PROPOSAL_MADE", me.intent);
  };

  if (p.prepaid) return propose({ type: "prepaid" });
  if (p.rto) return propose({ type: "rto", reason: "Customer asked to return it" });
  if (p.pincode) {
    if (p.pincode.startsWith("6419")) {
      me.intent = `Address with pincode ${p.pincode}: not serviceable`;
      say(T(L, "badPin", { pin: p.pincode })); c.state = "collecting"; c.quick_replies = null; return;
    }
    return propose({ type: "address", line1: p.rest || "—", landmark: p.landmark ?? "", city: "", pincode: p.pincode });
  }
  if (p.newDay && !p.date) {
    me.intent = "Wants a new day"; c.state = "collecting";
    say(T(L, "askDay")); c.quick_replies = (["today", "tomorrow", "dayAfter"] as const).map((d) => ({ label: T(L, d), value: T(L, d) })); return;
  }
  if (p.date) c.draft.date = p.date;
  if (p.slot) c.draft.slot = p.slot;
  if (c.draft.date && c.draft.slot) return propose({ type: "reattempt", date: c.draft.date, slot: c.draft.slot });
  if (c.draft.date) {
    me.intent = "Re-attempt: day given, time not given"; c.state = "collecting";
    say(T(L, "askSlot")); c.quick_replies = (["morning", "afternoon", "evening"] as const).map((s) => ({ label: T(L, s), value: T(L, s) })); return;
  }
  if (c.draft.slot) {
    me.intent = "Re-attempt: time given, day not given"; c.state = "collecting";
    say(T(L, "askDay")); c.quick_replies = (["today", "tomorrow", "dayAfter"] as const).map((d) => ({ label: T(L, d), value: T(L, d) })); return;
  }
  me.intent = "Unclear"; c.state = "collecting";
  say(T(L, "unclear")); c.quick_replies = chips(L, c.shipment.reason_code);
}

export async function mockFetch(method: string, path: string, body: unknown): Promise<Response> {
  await wait(250 + Math.random() * 250);
  const b = (body ?? {}) as Record<string, string>;
  const authed = sessionStorage.getItem(AUTH) === "1";
  let m: RegExpMatchArray | null;

  if (method === "GET" && path === "/api/demo/info") return json(200, { ops_passcode: PASSCODE });
  if (method === "POST" && path === "/api/demo/conversations") {
    const reason = b.reason_code as ReasonCode, L = b.language as Lang;
    if (!OPENERS[reason] || !(L in OPENERS[reason])) return err(422, "INVALID_INPUT", "Unknown reason or language");
    const all = load();
    if (all.filter((c) => c.source === "demo").length >= 30) return err(429, "DEMO_LIMIT", "Today’s demo limit is reached. Try again tomorrow.");
    const brands = ["Plum", "boAt", "Mamaearth", "Snitch", "Bewakoof"], brand = brands[all.length % brands.length];
    const names: Record<Lang, string> = { en: "Asha", hinglish: "Asha", hi: "आशा", ta: "ஆஷா" };
    const c: Conv = {
      conversation_id: crypto.randomUUID(), source: "demo", read_only: false, state: "contacted", language: L, pending: null,
      customer_first_name: names[L], phone_masked: "98xxxxxx21", needs_attention: false, attention_reason: null,
      shipment: { awb: `DLV${100000 + Math.floor(Math.random() * 9000)}`, brand, reason_code: reason, courier_remark: "Demo", attempt_no: 1, cod_amount: 749, payment_mode: "COD" },
      messages: [{ id: mid(), sender: "agent", text: OPENERS[reason][L].replace("{name}", names[L]).replace("{brand}", brand), at: now() }],
      timeline: [{ type: "NDR_RECEIVED", detail: "Demo NDR", at: now() }, { type: "FIRST_MESSAGE_SENT", detail: L, at: now() }],
      brand, quick_replies: chips(L, reason), before_takeover: null, draft: {}, created_at: now(),
    };
    all.unshift(c); save(all);
    return json(200, { conversation_id: c.conversation_id });
  }

  if ((m = path.match(/^\/api\/chat\/([^/]+)$/)) && method === "GET") {
    const c = load().find((x) => x.conversation_id === decodeURIComponent(m![1]));
    return c ? json(200, chatView(c)) : err(404, "NOT_FOUND", "Unknown chat link");
  }
  if ((m = path.match(/^\/api\/chat\/([^/]+)\/messages$/)) && method === "POST") {
    const text = (b.text ?? "").trim();
    if (!text || text.length > 1000) return err(422, "INVALID_INPUT", "Empty or too long");
    await wait(500);
    const r = mutate(decodeURIComponent(m[1]), (c) => {
      if (c.state === "opted_out" || c.state === "closed") return "locked";
      agentTurn(c, text); setAttention(c); return chatView(c);
    });
    if (r === null) return err(404, "NOT_FOUND", "Unknown chat link");
    if (r === "locked") return err(409, "CONFLICT", "This chat has ended");
    return json(200, r);
  }

  if (method === "POST" && path === "/api/ops/login") {
    if (b.passcode?.trim() !== PASSCODE) return err(401, "UNAUTHORIZED", "Wrong passcode");
    sessionStorage.setItem(AUTH, "1"); return json(204);
  }
  if (!path.startsWith("/api/ops/")) return err(404, "NOT_FOUND", "No such endpoint");
  if (!authed) return err(401, "UNAUTHORIZED", "Sign in first");

  const url = new URL(path, location.origin), q = url.searchParams;
  const pick = (c: Conv) => (!q.get("state") || c.state === q.get("state")) && (!q.get("reason_code") || c.shipment.reason_code === q.get("reason_code"))
    && (!q.get("brand") || c.brand === q.get("brand")) && (!q.get("language") || c.language === q.get("language"));

  if (method === "GET" && url.pathname === "/api/ops/conversations") {
    const items = load().filter(pick).filter((c) => q.get("needs_attention") !== "true" || c.needs_attention).map(listView);
    const rank = (i: ListItem) => (i.attention_reason === "no_reply" || i.attention_reason === "write_unknown" ? 0 : i.attention_reason === "desk_active" ? 1 : 2);
    items.sort((a, z) => rank(a) - rank(z) || z.last_message_at.localeCompare(a.last_message_at));
    return json(200, { items: items.slice(0, 200) });
  }
  if (method === "GET" && url.pathname === "/api/ops/metrics") {
    const all = load().filter(pick).filter((c) => c.source !== "eval");
    const replied = all.filter((c) => c.messages.some((x) => x.sender === "customer")).length;
    const resolvedC = all.filter((c) => ["resolved", "opted_out", "closed"].includes(c.state));
    const rescued = all.filter((c) => c.state === "resolved" && !c.timeline.some((t) => t.detail === "Return booked")).length;
    const mins = resolvedC.map((c) => (Date.parse(c.messages.at(-1)!.at) - Date.parse(c.messages[0].at)) / 60_000).sort((a, z) => a - z);
    const cost = Math.round(all.length * 0.62 * 100) / 100;
    return json(200, {
      contacted: all.length, replied, resolved: resolvedC.length, rescued, rescued_pct: all.length ? rescued / all.length : 0,
      median_minutes_to_resolve: mins.length ? Math.round(mins[Math.floor(mins.length / 2)]) : null,
      cost_inr_total: cost, cost_per_rescue_inr: rescued ? Math.round((cost / rescued) * 100) / 100 : null,
    });
  }
  if ((m = url.pathname.match(/^\/api\/ops\/conversations\/([^/]+)(?:\/(takeover|handback|messages))?$/))) {
    const cid = decodeURIComponent(m[1]), action = m[2];
    if (method === "GET" && !action) {
      const c = load().find((x) => x.conversation_id === cid);
      return c ? json(200, detailView(c)) : err(404, "NOT_FOUND", "No such conversation");
    }
    if (method === "POST" && action) {
      const text = (b.text ?? "").trim();
      if (action === "messages" && (!text || text.length > 1000)) return err(422, "INVALID_INPUT", "Empty or too long");
      const r = mutate(cid, (c) => {
        if (c.read_only) return "ro";
        if (action !== "handback" && ["writing", "closed", "opted_out"].includes(c.state)) return `state:${c.state}`;
        const ev = (type: string, detail: string) => c.timeline.push({ type, detail, at: now() });
        const take = () => { if (c.state !== "human") { c.before_takeover = c.state; c.state = "human"; ev("TAKEOVER", "You took over"); } };
        if (action === "takeover") take();
        if (action === "messages") { take(); c.messages.push({ id: mid(), sender: "desk", text, at: now() }); ev("DESK_MESSAGE", text.slice(0, 60)); }
        if (action === "handback" && c.state === "human") { c.state = c.before_takeover ?? "collecting"; c.before_takeover = null; ev("HANDBACK", "Handed back to the assistant"); }
        setAttention(c);
        return detailView(c);
      });
      if (r === null) return err(404, "NOT_FOUND", "No such conversation");
      if (r === "ro") return err(409, "CONFLICT", "Automated test chats can’t be changed");
      if (typeof r === "string" && r.startsWith("state:")) return err(409, "CONFLICT", `conversation is ${r.slice(6)}`);
      return json(200, r);
    }
  }
  return err(404, "NOT_FOUND", "No such endpoint");
}
