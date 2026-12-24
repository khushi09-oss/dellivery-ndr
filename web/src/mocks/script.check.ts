// Every chip the mock offers, in every language, must be understood as its own action. Run: npm run check
import { chips, yesNo, parse } from "./script.ts";
const langs = ["en", "hinglish", "hi", "ta"] as const;
let bad = 0;
const want = (label: string, ok: boolean, what: string) => { if (!ok) { bad++; console.log("NOT UNDERSTOOD", label, "->", what); } };
for (const L of langs) {
  const [yes, change] = yesNo(L);
  want(yes.value, parse(yes.value).yes, "yes"); want(change.value, parse(change.value).no && !parse(change.value).yes, "change");
  for (const r of ["CUSTOMER_NOT_REACHABLE", "COD_NOT_READY", "CUSTOMER_REFUSED"] as const) for (const q of chips(L, r)!) {
    const p = parse(q.value);
    want(q.value, !!(p.prepaid || p.rto || (p.date && p.slot)), "an action");
    // a "day after tomorrow" button must not be read as tomorrow
    const dayAfter = /day after|parso|परसों|மறுநாள்/i.test(q.value);
    if (p.date) want(q.value, (p.date === parse("day after").date) === dayAfter, "the day it names");
    if (q.label !== q.value) { bad++; console.log("label != value", q); }
  }
}
console.log(bad ? `${bad} problems` : "every chip in 4 languages is understood, value == label");
if (bad) throw new Error(`${bad} chips not understood`);
