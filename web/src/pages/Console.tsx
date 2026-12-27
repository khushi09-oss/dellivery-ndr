import { useEffect, useRef, useState } from "react";
import { api, ApiError, MOCK, type Detail, type Filters, type ListItem, type Metrics as MetricsData, type TimelineEvent } from "../api";
import { ATTENTION, LANGS, REASONS, STATES, dateLabel, htmlLang, inr, count, onLink, timeOf, usePoll, whenOf } from "../lib";

type Tab = "conversations" | "metrics";

export default function Console({ tab }: { tab: Tab }) {
  const [authed, setAuthed] = useState<boolean | null>(null);
  const [filters, setFilters] = useState<Filters>({});
  const onAuthError = (e: unknown) => { if (e instanceof ApiError && e.status === 401) setAuthed(false); else throw e; };

  useEffect(() => { document.title = tab === "metrics" ? "Metrics · NDR Rescue" : "Conversations · NDR Rescue"; }, [tab]);
  useEffect(() => { api.list({ needs_attention: true }).then(() => setAuthed(true), (e) => { if (e instanceof ApiError && e.status === 401) setAuthed(false); else setAuthed(true); }); }, []);

  if (authed === null) return <p className="loading" role="status">Loading…</p>;
  if (!authed) return <Login onDone={() => setAuthed(true)} />;

  return (
    <div className="app">
      <header className="topbar">
        <a className="wordmark" href="/" onClick={onLink}><img src="/logo.svg" alt="" width="22" height="22" /><span className="wm-text">NDR Rescue <span className="quiet">for Dellivery</span></span></a>
        <nav className="nav-tabs" aria-label="Sections">
          <a href="/console" onClick={onLink} aria-current={tab === "conversations" ? "page" : undefined}>Conversations</a>
          <a href="/console/metrics" onClick={onLink} aria-current={tab === "metrics" ? "page" : undefined}>Metrics</a>
        </nav>
        <span className="spacer" />
        {MOCK && <span className="quiet sample">Sample data</span>}
        <a className="linkish to-start" href="/" onClick={onLink}>Try as customer</a>
      </header>
      {tab === "metrics"
        ? <Metrics filters={filters} onAuthError={onAuthError} />
        : <Conversations filters={filters} setFilters={setFilters} onAuthError={onAuthError} />}
    </div>
  );
}

function Login({ onDone }: { onDone: () => void }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  // the demo server already shows its passcode on the start page: use it, so nobody copies it by hand
  const [trying, setTrying] = useState(true);
  useEffect(() => {
    let live = true;
    api.demoInfo().then((d) => d.ops_passcode ? api.login(d.ops_passcode).then(() => { if (live) onDone(); }) : Promise.reject(new Error("no demo passcode")))
      .catch(() => { if (live) setTrying(false); });
    return () => { live = false; };
  }, []);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy || !code.trim()) return;
    setBusy(true); setError("");
    try { await api.login(code.trim()); onDone(); }
    catch (err) { setError(err instanceof ApiError && err.status === 401 ? "That passcode didn’t work. Check it on the start page and try again." : "Couldn’t reach the server. Try again in a moment."); }
    finally { setBusy(false); }
  }
  if (trying) return <p className="loading" role="status">Opening the console…</p>;
  return (
    <main className="start start--narrow">
      <header className="brand"><img src="/logo.svg" alt="" width="28" height="28" /><span>NDR Rescue</span><span className="quiet">for Dellivery</span></header>
      <form className="login-card" onSubmit={submit} aria-labelledby="login-title">
        <img src="/figures/rack.svg" alt="" width="74" height="88" />
        <h1 id="login-title">Ops console</h1>
        <p className="muted">Enter the desk passcode. For the demo it is on the start page.</p>
        <label htmlFor="passcode">Passcode</label>
        <input id="passcode" className="input" value={code} onChange={(e) => setCode(e.target.value)} autoComplete="off" spellCheck={false} autoFocus
          aria-invalid={error ? true : undefined} aria-describedby={error ? "passcode-error" : undefined} />
        {error && <p id="passcode-error" className="field-error" role="alert">{error}</p>}
        <button className="btn btn--primary btn--lg" aria-disabled={busy || !code.trim() || undefined}>{busy ? "Signing in…" : "Sign in"}</button>
        <a className="linkish" href="/" onClick={onLink}>Back to start</a>
      </form>
    </main>
  );
}

/* ---------- conversations ---------- */

function Conversations({ filters, setFilters, onAuthError }: { filters: Filters; setFilters: (f: Filters) => void; onAuthError: (e: unknown) => void }) {
  // a link from a demo chat opens that chat, so show it in the list too
  const [view, setView] = useState<"needs" | "all">(() => new URLSearchParams(location.search).get("c") ? "all" : "needs");
  const [showFilters, setShowFilters] = useState(false);
  const [items, setItems] = useState<ListItem[] | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [needsCount, setNeedsCount] = useState(0);
  const [allCount, setAllCount] = useState(0);
  const [openId, setOpenId] = useState<string | null>(() => new URLSearchParams(location.search).get("c"));

  usePoll(async () => {
    try {
      const all = (await api.list(filters)).items;
      const needs = all.filter((i) => i.needs_attention);
      setNeedsCount(needs.filter((i) => i.attention_reason !== "desk_active").length);
      setAllCount(all.length);
      setItems(view === "needs" ? needs : all);
      setLoadError(false);
    } catch (e) { setLoadError(true); onAuthError(e); }
  }, 5000, [view, JSON.stringify(filters)]);

  const open = (cid: string | null) => {
    const was = openId;
    setOpenId(cid);
    // on a phone the list was hidden: give focus back to the row that opened it
    if (!cid && was) requestAnimationFrame(() => document.querySelector<HTMLElement>(`[data-id="${CSS.escape(was)}"]`)?.focus());
    const u = new URL(location.href);
    if (cid) u.searchParams.set("c", cid); else u.searchParams.delete("c");
    history.replaceState(null, "", u);
  };

  const brands = [...new Set((items ?? []).map((i) => i.brand))].sort();
  const set = (k: keyof Filters) => (e: React.ChangeEvent<HTMLSelectElement>) => setFilters({ ...filters, [k]: e.target.value || undefined });
  const active = Object.values(filters).filter(Boolean).length;

  return (
    <div className="panes" data-open={openId ? "true" : "false"}>
      <section className="pane" aria-label="Conversations">
        <h1 className="visually-hidden">Conversations</h1>
        <div className="list-head">
          <div className="seg" role="group" aria-label="Show">
            <button aria-pressed={view === "needs"} onClick={() => setView("needs")}>Needs you{needsCount > 0 && <span className="count">{needsCount}</span>}</button>
            <button aria-pressed={view === "all"} onClick={() => setView("all")}>All</button>
          </div>
          <button className="linkish" aria-expanded={showFilters} aria-controls="filters" onClick={() => setShowFilters(!showFilters)}>Filters{active ? ` (${active})` : ""}</button>
        </div>
        <form className="filters" id="filters" hidden={!showFilters} onSubmit={(e) => e.preventDefault()} onReset={() => setFilters({})} aria-label="Filters">
          <label>State<select className="select" value={filters.state ?? ""} onChange={set("state")}><option value="">Any</option>{Object.entries(STATES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label>Why it failed<select className="select" value={filters.reason_code ?? ""} onChange={set("reason_code")}><option value="">Any</option>{Object.entries(REASONS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label>Brand<select className="select" value={filters.brand ?? ""} onChange={set("brand")}><option value="">Any</option>{[...new Set([...brands, ...(filters.brand ? [filters.brand] : [])])].map((b) => <option key={b}>{b}</option>)}</select></label>
          <label>Language<select className="select" value={filters.language ?? ""} onChange={set("language")}><option value="">Any</option>{Object.entries(LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <div className="filters-actions"><button className="linkish" type="reset">Clear</button></div>
        </form>
        {loadError && <p className="field-error list-empty" role="alert">Couldn’t load conversations. Trying again…</p>}
        {items === null ? (loadError ? null : <p className="loading" role="status">Loading…</p>)
          : items.length === 0 ? (
            <p className="quiet list-empty">
              {view === "needs" ? "Nothing waiting." : "No conversations match."}
              {/* an empty desk is a dead end for a first visit: point at the chats that do exist */}
              {view === "needs" && allCount > 0 && <> <button className="linkish" onClick={() => { setView("all"); document.querySelector<HTMLElement>(".seg button:last-child")?.focus(); }}>See all {count(allCount)} chat{allCount === 1 ? "" : "s"}</button></>}
            </p>
          )
          : (
            <ul className="list">
              {items.map((i) => (
                <li key={i.conversation_id}>
                  <button className="item" data-id={i.conversation_id} aria-current={i.conversation_id === openId ? "true" : undefined} onClick={() => open(i.conversation_id)}>
                    <span className="name">{nameOf(i.customer_first_name)}{i.source === "eval" && <span className="tag">Automated test</span>}</span>
                    <span className="time">{whenOf(i.last_message_at)}</span>
                    <span className={`line${i.attention_reason && i.attention_reason !== "desk_active" ? " line--attn" : ""}`}>
                      {i.attention_reason ? ATTENTION[i.attention_reason] : `${STATES[i.state]} · ${i.brand}`}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
      </section>
      <main className="pane" aria-label="Conversation">
        {openId ? <Conversation id={openId} onClose={() => open(null)} onAuthError={onAuthError} />
          : view === "needs" && items?.length === 0
            ? <div className="figure fade-in"><img src="/figures/rack.svg" alt="" width="200" height="239" /><h2>All caught up</h2><p>{active ? "Nothing needs a person with these filters." : "The assistant is handling every chat. Anything that needs a person lands here."}</p></div>
            : <div className="figure"><p>Pick a conversation to read it.</p></div>}
      </main>
    </div>
  );
}

/** The server may not know a first name; never show a blank heading. */
const nameOf = (n: string | null | undefined) => n?.trim() || "Customer";

const EVENT_TEXT: Record<string, string> = {
  NDR_RECEIVED: "Delivery failed", FIRST_MESSAGE_SENT: "First message sent", PROPOSAL_MADE: "Proposed", CONFIRMED: "Customer confirmed",
  WRITE_SENT: "Sent to the courier", WRITE_OK: "Courier updated", WRITE_REJECTED: "Courier rejected the update", WRITE_UNKNOWN: "Courier didn’t answer clearly",
  WRITE_RECONCILED: "Courier update confirmed", REMINDER_SENT: "Reminder sent", HANDED_TO_OPS: "Handed to the desk", CHANGE_REQUESTED: "Desk asked to help", DUPLICATE_SKIPPED: "Not sent: another chat already did this", TAKEOVER: "Taken over",
  HANDBACK: "Handed back", DESK_MESSAGE: "", OPTED_OUT: "Customer stopped messages", CLOSED: "Chat closed",
};
/** The step's name, then the server's short note; a reason code becomes its plain name. */
const eventLine = (e: TimelineEvent) => {
  const note = e.detail ?? ""; // null when the step has no note (TAKEOVER, HANDBACK, …)
  const detail = note in REASONS ? REASONS[note as keyof typeof REASONS]
    // "reattempt 2026-12-26 evening" reads as "re-attempt on Sat, 26 Dec, evening"
    : note.replace(/^reattempt (\d{4}-\d{2}-\d{2})\b ?/, (_, ymd: string) => `re-attempt on ${dateLabel(ymd, "en")}, `).replace(/, $/, "");
  return [EVENT_TEXT[e.type] || e.type, detail].filter(Boolean).join(": ");
};
const eventTone = (t: string) => (["WRITE_UNKNOWN", "WRITE_REJECTED", "HANDED_TO_OPS", "CHANGE_REQUESTED"].includes(t) ? "bad" : ["WRITE_OK", "WRITE_RECONCILED"].includes(t) ? "ok" : ["TAKEOVER", "HANDBACK"].includes(t) ? "person" : "");

function Conversation({ id, onClose, onAuthError }: { id: string; onClose: () => void; onAuthError: (e: unknown) => void }) {
  const [d, setD] = useState<Detail | null>(null);
  const [missing, setMissing] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const thread = useRef<HTMLOListElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const loaded = d?.conversation_id === id;
  // on a phone the list hides when a conversation opens, so focus moves to its name
  useEffect(() => { if (loaded && matchMedia("(max-width: 52rem)").matches) title.current?.focus(); }, [loaded, id]);

  usePoll(async () => {
    try { setD(await api.detail(id)); setMissing(false); }
    catch (e) { if (e instanceof ApiError && e.status === 404) setMissing(true); else onAuthError(e); }
  }, 5000, [id]);
  useEffect(() => { setD(null); setText(""); setError(""); }, [id]);
  const size = (d?.messages.length ?? 0) + (d?.timeline.length ?? 0);
  useEffect(() => { thread.current?.scrollTo({ top: thread.current.scrollHeight }); }, [size]);

  async function act(fn: () => Promise<Detail>) {
    setBusy(true); setError("");
    try { setD(await fn()); return true; }
    catch (e) {
      if (e instanceof ApiError && e.status === 409) setError(d?.read_only ? "This is an automated test chat, so it can’t be changed." : `Not possible right now: ${e.message}`);
      else if (e instanceof ApiError && e.status === 401) onAuthError(e);
      else setError("That didn’t go through. Try again.");
      return false;
    } finally { setBusy(false); }
  }

  if (missing) return <div className="figure"><p>This conversation no longer exists.</p><button className="btn" onClick={onClose}>Back to the list</button></div>;
  if (!d) return <p className="loading" role="status">Loading…</p>;

  const s = d.shipment, mine = d.state === "human", who = nameOf(d.customer_first_name);
  // the server refuses take over and desk messages in these states (409)
  const locked = d.state === "writing" || d.state === "closed" || d.state === "opted_out";
  // messages and timeline events in one line of time; desk messages already show as bubbles
  const rows: ({ k: "m"; m: Detail["messages"][number] } | { k: "e"; e: TimelineEvent })[] = [
    ...d.messages.map((m) => ({ k: "m" as const, m })),
    ...d.timeline.filter((e) => e.type !== "DESK_MESSAGE" && e.type !== "FIRST_MESSAGE_SENT").map((e) => ({ k: "e" as const, e })),
  ].sort((a, b) => Date.parse(a.k === "m" ? a.m.at : a.e.at) - Date.parse(b.k === "m" ? b.m.at : b.e.at) || (a.k === "m" ? -1 : 1));

  return (
    <div className="convo">
      <header className="convo-head">
        <button className="linkish mobile-only" onClick={onClose} aria-label="Back to the list">←</button>
        <div>
          <h2 ref={title} tabIndex={-1}>{who}{d.read_only && <span className="tag">Automated test</span>}</h2>
          <p>{s.brand} order, {inr(s.cod_amount)} {s.payment_mode === "COD" ? "cash on delivery" : s.payment_mode.toLowerCase()}. {REASONS[s.reason_code]}. Writes in {LANGS[d.language]}. <span className="measured" translate="no">{d.phone_masked}</span> · <span className="measured" translate="no">{s.awb}</span></p>
        </div>
        {!d.read_only && (() => {
          // one button that changes its job, so keyboard focus stays on it
          const off = busy || (!mine && locked);
          return <button className={`btn${mine ? "" : " btn--primary"}`} aria-disabled={off || undefined}
            onClick={() => { if (!off) act(() => (mine ? api.handback(id) : api.takeover(id))); }}>{mine ? "Hand back to assistant" : "Take over"}</button>;
        })()}
      </header>

      <div className="banners">
      {d.attention_reason === "write_unknown" && <p className="banner"><strong>Courier save unclear.</strong> The update may not be booked. Take over and confirm with {who}.</p>}
      {d.attention_reason === "change_requested" && <p className="banner"><strong>Wants to change a finished update.</strong> The courier was already updated. Take over to help {who}.</p>}
      {d.attention_reason === "no_reply" && <p className="banner"><strong>No reply after the reminder.</strong> A message from a person often gets an answer.</p>}
      {mine && <p className="banner"><strong>You are replying to {who}.</strong> The assistant is paused until you hand back.</p>}
      {d.read_only && <p className="banner banner--quiet">The graders’ automated test is running here. You can watch, but not reply.</p>}
      </div>

      <ol className="thread ops-thread" ref={thread} aria-live="polite" aria-relevant="additions" aria-label="Messages and events">
        {rows.map((r, n) => r.k === "e" ? (
          <li key={`e${n}${r.e.type}`} className={`event${eventTone(r.e.type) ? ` event--${eventTone(r.e.type)}` : ""}`}>
            <time dateTime={r.e.at}>{timeOf(r.e.at)}</time><span>{eventLine(r.e)}</span>
          </li>
        ) : (
          <li key={r.m.id} className={`msg msg--${r.m.sender}`} lang={htmlLang(d.language)}>
            {r.m.sender === "desk" && <span className="who" lang="en">You, Dellivery desk</span>}
            {r.m.text}
            {r.m.intent && <span className="intent" lang="en">Understood: {r.m.intent}</span>}
            <time dateTime={r.m.at}>{timeOf(r.m.at)}</time>
          </li>
        ))}
      </ol>

      <div className="ops-composer">
        {d.state === "writing" && !mine && <p className="quiet">Saving to the courier. You can take over once it finishes.</p>}
        {!d.read_only && !locked && (
          <form onSubmit={async (e) => { e.preventDefault(); if (!busy && text.trim() && await act(() => api.deskSend(id, text.trim()))) setText(""); }}>
            <label className="visually-hidden" htmlFor="desk-msg">Reply to {who}</label>
            <input id="desk-msg" className="input" value={text} maxLength={1000} onChange={(e) => setText(e.target.value)}
              placeholder={mine ? `Reply to ${who}` : "Reply (pauses the assistant)"} autoComplete="off" />
            <button className="btn" aria-disabled={busy || !text.trim() || undefined}>Send</button>
          </form>
        )}
        {d.state === "closed" && <p className="quiet">This chat was closed. Nobody can write to {who} about this order.</p>}
        {d.state === "opted_out" && <p className="quiet">{who} stopped messages. Nobody can write to them about this order.</p>}
        {error && <p className="field-error" role="alert">{error}</p>}
      </div>
    </div>
  );
}

/* ---------- metrics ---------- */

function Metrics({ filters, onAuthError }: { filters: Filters; onAuthError: (e: unknown) => void }) {
  const [m, setM] = useState<MetricsData | null>(null);
  const [failed, setFailed] = useState(false);
  usePoll(async () => { try { setM(await api.metrics(filters)); setFailed(false); } catch (e) { setFailed(true); onAuthError(e); } }, 5000, [JSON.stringify(filters)]);
  if (!m) return failed
    ? <div className="figure"><img src="/figures/rack.svg" alt="" width="160" height="192" /><h2>Metrics aren’t available yet</h2><p>The numbers will show here as soon as the server provides them. Conversations work as usual.</p></div>
    : <p className="loading" role="status">Loading…</p>;
  const pct = (n: number) => (m.contacted ? `${Math.round((n / m.contacted) * 1000) / 10}%` : "–");
  const active = Object.values(filters).filter(Boolean).length;
  return (
    <main className="metrics-page">
      <header><h1>Pilot so far</h1>{active > 0 && <span className="quiet">{active} filter{active > 1 ? "s" : ""} on</span>}</header>
      <p><strong>{count(m.rescued)} parcel{m.rescued === 1 ? "" : "s"} rescued</strong> out of {count(m.contacted)} customer{m.contacted === 1 ? "" : "s"} reached: re-booked, address fixed or paid online instead of going back.</p>
      <table className="funnel">
        <caption className="visually-hidden">From customers contacted to parcels rescued</caption>
        <thead><tr><th scope="col">Step</th><th scope="col" className="num">Count</th><th scope="col" className="num">Share of contacted</th></tr></thead>
        <tbody>
          <tr><th scope="row">Contacted</th><td className="num">{count(m.contacted)}</td><td className="num">{m.contacted ? "100%" : "–"}</td></tr>
          <tr><th scope="row">Replied</th><td className="num">{count(m.replied)}</td><td className="num">{pct(m.replied)}</td></tr>
          <tr><th scope="row">Resolved<span className="note">Includes returns and opt-outs</span></th><td className="num">{count(m.resolved)}</td><td className="num">{pct(m.resolved)}</td></tr>
          <tr className="lead"><th scope="row">Rescued</th><td className="num">{count(m.rescued)}</td><td className="num">{m.contacted ? `${Math.round(m.rescued_pct * 1000) / 10}%` : "–"}</td></tr>
        </tbody>
      </table>
      <dl className="kv">
        <div><dt>Median time to resolve</dt><dd className="measured">{m.median_minutes_to_resolve === null ? "–" : m.median_minutes_to_resolve < 1 ? "Under 1 min" : `${count(Math.round(m.median_minutes_to_resolve))} min`}</dd></div>
        <div><dt>Cost per rescue<span className="note">AI spend divided by rescued parcels ({inr(m.cost_inr_total)} in all, at Gemini paid-tier list price)</span></dt><dd className="measured">{m.cost_per_rescue_inr === null ? "–" : inr(m.cost_per_rescue_inr)}</dd></div>
      </dl>
    </main>
  );
}
