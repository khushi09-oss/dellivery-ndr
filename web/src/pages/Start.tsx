import { useEffect, useState } from "react";
import { api, ApiError, MOCK, type Lang, type ReasonCode } from "../api";
import { LANGS, REASONS, markDemo, navigate, onLink } from "../lib";

const LANG_LABELS: Record<Lang, { label: string; lang?: string }> = {
  en: { label: "English" }, hinglish: { label: "Hinglish" }, hi: { label: "हिंदी", lang: "hi" }, ta: { label: "தமிழ்", lang: "ta" },
};

export default function Start() {
  const [reason, setReason] = useState<ReasonCode>("CUSTOMER_NOT_REACHABLE");
  const [lang, setLang] = useState<Lang>("en");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [passcode, setPasscode] = useState<string | null>(null);

  useEffect(() => { document.title = "NDR Rescue for Dellivery"; api.demoInfo().then((d) => setPasscode(d.ops_passcode), () => setPasscode("")); }, []);

  async function start(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true); setError("");
    try {
      const { conversation_id } = await api.startDemo(reason, lang);
      markDemo(conversation_id);
      navigate(`/chat/${encodeURIComponent(conversation_id)}`);
    } catch (err) {
      setBusy(false);
      const code = err instanceof ApiError ? err.code : "";
      setError(code === "DEMO_LIMIT" ? "Today’s demo limit is reached. Try again tomorrow; the ops console still works."
        : code === "DEMO_UNAVAILABLE" ? "The demo isn’t set up on this server right now. The ops console still works."
        : "Couldn’t reach the courier’s test system. Try again in a moment.");
    }
  }

  return (
    <main className="start">
      <header className="brand"><img src="/logo.svg" alt="" width="28" height="28" /><span>NDR Rescue</span><span className="quiet">for Dellivery</span></header>
      <div className="start-card">
        <form onSubmit={start} aria-labelledby="start-title">
          <h1 id="start-title">Rescue a failed delivery</h1>
          <p className="lead">Play the customer whose cash-on-delivery parcel just failed. The assistant replies in your language.</p>
          <fieldset>
            <legend>Why it failed</legend>
            <div className="options">
              {(Object.keys(REASONS) as ReasonCode[]).map((r) => (
                <label className="option" key={r}><input type="radio" name="reason" checked={reason === r} onChange={() => setReason(r)} /><span>{REASONS[r]}</span></label>
              ))}
            </div>
            {/* the courier's test system serves only a few pincodes; it publishes no list, these two were probed */}
            <p className="quiet start-hint" aria-live="polite">{reason === "ADDRESS_ISSUE" ? <>The test courier only delivers to a few pincodes. Try <span className="measured" translate="no">560038</span> or <span className="measured" translate="no">600020</span>.</> : null}</p>
          </fieldset>
          <fieldset>
            <legend>Language</legend>
            <div className="options">
              {(Object.keys(LANGS) as Lang[]).map((l) => (
                <label className="option" key={l}><input type="radio" name="lang" checked={lang === l} onChange={() => setLang(l)} /><span lang={LANG_LABELS[l].lang}>{LANG_LABELS[l].label}</span></label>
              ))}
            </div>
          </fieldset>
          <div><button className="btn btn--primary btn--lg" aria-disabled={busy || undefined}>{busy ? "Starting…" : "Start as customer"}</button></div>
          {error && <p className="field-error" role="alert">{error}</p>}
        </form>
        <section aria-labelledby="ops-title">
          <h2 id="ops-title">Ops console</h2>
          <p className="muted">Watch every chat live, take over, and see what was rescued.</p>
          {passcode && <div className="passcode"><span className="muted">Passcode</span><span className="measured" translate="no">{passcode}</span></div>}
          <div><a className="btn btn--lg" href="/console" onClick={onLink}>Open ops console</a></div>
          {MOCK && <p className="quiet">Sample data: this build runs without the backend.</p>}
          <img className="ops-figure" src="/figures/rack.svg" alt="" width="200" height="239" />
        </section>
      </div>
      <section className="how" aria-labelledby="how-title">
        <h2 id="how-title">How it works</h2>
        <ol>
          <li><img src="/figures/rerouted.svg" alt="" width="136" height="96" loading="lazy" /><h3>A delivery fails</h3><p>The courier marks it, and the customer gets a message in their language.</p></li>
          <li><img src="/figures/calendar.svg" alt="" width="105" height="96" loading="lazy" /><h3>They pick a fix in chat</h3><p>Come again, change the address, or pay online. One tap, then a read-back to confirm.</p></li>
          <li><img src="/figures/rack.svg" alt="" width="80" height="96" loading="lazy" /><h3>The desk sees only what needs a person</h3><p>The courier is updated for them. Anything unclear lands with your team.</p></li>
        </ol>
      </section>
    </main>
  );
}
