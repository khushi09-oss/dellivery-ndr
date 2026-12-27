// Every chip the mock offers, in every language and on every weekday, must be understood as its own action
// and never land on a Sunday. Run: npm run check
import { bookable, chips, dayChips, yesNo, parse, weekday, cityOf } from "./script.ts";
const langs = ["en", "hinglish", "hi", "ta"] as const;
let bad = 0;
const want = (label: string, ok: boolean, what: string) => { if (!ok) { bad++; console.log("NOT UNDERSTOOD", label, "->", what); } };
const ymd = (now: number, n: number) => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date(now + n * 86_400_000));

// Mon 28 Dec 2026 to Sun 3 Jan 2027, at 11:30 IST
for (let d = 0; d < 7; d++) {
  const now = Date.parse("2026-12-28T06:00:00Z") + d * 86_400_000;
  const [n1, n2] = bookable(now);
  for (const L of langs) {
    const [yes, change] = yesNo(L);
    want(yes.value, parse(yes.value).yes, "yes"); want(change.value, parse(change.value).no && !parse(change.value).yes, "change");
    for (const r of ["CUSTOMER_NOT_REACHABLE", "COD_NOT_READY", "CUSTOMER_REFUSED"] as const) {
      const days = chips(L, r, now)!.filter((q) => parse(q.value, now).date);
      days.forEach((q, i) => {
        const p = parse(q.value, now);
        want(q.value, !!p.slot, "a time of day");
        want(q.value, p.date === ymd(now, i < 2 ? n1 : n2), `the day it names (${ymd(now, i < 2 ? n1 : n2)}, got ${p.date})`);
        want(q.value, weekday(p.date!) !== 0, "not a Sunday");
      });
      for (const q of chips(L, r, now)!) {
        const p = parse(q.value, now);
        want(q.value, !!(p.prepaid || p.rto || (p.date && p.slot)), "an action");
        if (q.label !== q.value) { bad++; console.log("label != value", q); }
      }
    }
    for (const q of dayChips(L, now)) want(q.value, !!parse(q.value, now).date && weekday(parse(q.value, now).date!) !== 0, "a bookable day");
  }
}
// the backend's own examples (Fri 25 and Sat 26 Dec 2026)
const en = (iso: string) => chips("en", "CUSTOMER_NOT_REACHABLE", Date.parse(iso))!.map((q) => q.label).join(" | ");
want(en("2026-12-25T06:00:00Z"), en("2026-12-25T06:00:00Z") === "Tomorrow morning | Tomorrow evening | Monday morning", "Friday's chips");
want(en("2026-12-26T06:00:00Z"), en("2026-12-26T06:00:00Z") === "Day after tomorrow morning | Day after tomorrow evening | Tuesday morning", "Saturday's chips");
for (const [pin, city] of [["560038", "Bengaluru"], ["400001", "Mumbai"], ["400701", ""], ["110001", "Delhi"], ["641901", ""]]) want(`${pin} -> ${cityOf(pin)}`, cityOf(pin) === city, "pincode city like agent.PIN_CITY");

console.log(bad ? `${bad} problems` : "every chip in 4 languages, on every weekday, is understood, never a Sunday, value == label");
if (bad) throw new Error(`${bad} chips not understood`);
