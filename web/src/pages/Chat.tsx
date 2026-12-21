import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { api, ApiError, type Chat as ChatData, type Lang, type Pending } from "../api";
import { WORDS, dateLabel, htmlLang, timeOf, usePoll } from "../lib";

type Outbox = { text: string; failed: boolean } | null;

export default function Chat({ id }: { id: string }) {
  const [chat, setChat] = useState<ChatData | null>(null);
  const [missing, setMissing] = useState(false);
  const [outbox, setOutbox] = useState<Outbox>(null);
  const [draft, setDraft] = useState("");
  const thread = useRef<HTMLOListElement>(null);
  const sending = outbox !== null && !outbox.failed;

  usePoll(async () => {
    if (sending) return;
    try { setChat(await api.chat(id)); setMissing(false); }
    catch (e) { if (e instanceof ApiError && e.status === 404) setMissing(true); }
  }, 3000, [id, sending]);

  async function send(text: string) {
    text = text.trim();
    if (!text || sending) return;
    setOutbox({ text, failed: false });
    setDraft("");
    try { setChat(await api.send(id, text)); setOutbox(null); }
    catch (e) {
      if (e instanceof ApiError && e.status !== 0) { setOutbox(null); setChat(await api.chat(id).catch(() => chat)); }
      else setOutbox({ text, failed: true });
    }
  }

  // retry an unsent message when the connection comes back
  useEffect(() => {
    if (!outbox?.failed) return;
    const retry = () => send(outbox.text);
    addEventListener("online", retry);
    const t = setTimeout(retry, 8000);
    return () => { removeEventListener("online", retry); clearTimeout(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [outbox]);

  const count = (chat?.messages.length ?? 0) + (outbox ? 1 : 0) + (chat?.state ?? "").length;
  useLayoutEffect(() => { thread.current?.scrollTo({ top: thread.current.scrollHeight }); }, [count]);

  const L: Lang = chat?.language ?? "en";
  const w = WORDS[L];
  useEffect(() => { document.title = chat ? w.title.replace("{brand}", chat.brand) : "Dellivery"; }, [chat, w]);

  if (missing) return (
    <main className="chat gone" lang={htmlLang(L)}>
      <header className="chat-head"><div><h1>{w.help}</h1></div></header>
      <div className="figure"><img src="/figures/rerouted.svg" alt="" width="180" /><h2>{w.missingTitle}</h2><p>{w.missingBody}</p></div>
    </main>
  );
  if (!chat) return <main className="chat"><p className="loading" role="status">…</p></main>;

  const locked = chat.state === "opted_out" || chat.state === "closed";
  const confirming = chat.state === "confirming" && chat.pending;
  const firstDesk = chat.messages.findIndex((m) => m.sender === "desk");

  return (
    <main className="chat" lang={htmlLang(L)}>
      <header className="chat-head">
        <div><h1>{w.title.replace("{brand}", chat.brand)}</h1><p>{w.help}</p></div>
      </header>

      <ol className="thread" ref={thread} aria-live="polite" aria-relevant="additions">
        {chat.messages.map((m, i) => (
          m.sender === "system" ? <li key={m.id} className="notice">{m.text}</li> : (
            <Fragmentish key={m.id} before={i === firstDesk ? <li className="notice notice--person">{w.deskJoined}</li> : null}>
              <li className={`msg msg--${m.sender} fade-in`}>
                {m.sender === "desk" && <span className="who">{w.desk}</span>}
                {m.text}
                <time dateTime={m.at}>{timeOf(m.at)}</time>
              </li>
            </Fragmentish>
          )
        ))}
        {outbox && <li className="msg msg--customer msg--pending">{outbox.text}<time>{outbox.failed ? w.notSent : "…"}</time></li>}
        {outbox?.failed && <li className="notice notice--bad" role="status">{w.offline}</li>}
        {sending && <li className="typing" aria-hidden="true"><span /><span /><span /></li>}
        {confirming && !sending && (
          <li className="confirm fade-in" aria-label={w.confirm}>
            <h2>{w.confirm}</h2>
            <Readback p={chat.pending} L={L} />
            {chat.quick_replies && (
              <div className="actions">
                {chat.quick_replies.slice(0, 2).map((q, i) => (
                  <button key={q.value} className={`btn${i === 0 ? " btn--primary" : ""}`} onClick={() => send(q.value)}>{q.label}</button>
                ))}
              </div>
            )}
          </li>
        )}
        {chat.state === "writing" && <li className="working" role="status">{w.working}<span className="bar" aria-hidden="true" /></li>}
        {chat.state === "resolved" && (
          <li className="confirm confirm--done fade-in"><img src="/figures/calendar.svg" alt="" width="84" /><h2>{w.done}</h2></li>
        )}
      </ol>

      <div className="quick">
        {!confirming && !locked && chat.state !== "writing" && chat.quick_replies?.map((q) => (
          <button key={q.value} className="btn" disabled={sending} onClick={() => send(q.value)}>{q.label}</button>
        ))}
      </div>

      {locked ? (
        <p className="locked">{chat.state === "opted_out" ? w.stopped : w.closed}</p>
      ) : (
        <form className="composer" onSubmit={(e) => { e.preventDefault(); send(draft); }}>
          <label className="visually-hidden" htmlFor="msg">{w.placeholder}</label>
          <input id="msg" className="input" placeholder={w.placeholder} value={draft} maxLength={1000} autoComplete="off"
            enterKeyHint="send" onChange={(e) => setDraft(e.target.value)} />
          <button className="btn btn--primary" aria-label={w.send} disabled={sending || !draft.trim()}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
          </button>
        </form>
      )}
    </main>
  );
}

function Fragmentish({ before, children }: { before: React.ReactNode; children: React.ReactNode }) {
  return <>{before}{children}</>;
}

function Readback({ p, L }: { p: Pending; L: Lang }) {
  const f = WORDS[L].fields;
  if (!p) return null;
  const rows: [string, string][] =
    p.type === "reattempt" ? [[f.date, dateLabel(p.date, L)], [f.slot, WORDS[L].slots[p.slot]]]
    : p.type === "address" ? [[f.address, [p.line1, p.city].filter(Boolean).join(", ")], ...(p.landmark ? [[f.landmark, p.landmark] as [string, string]] : []), [f.pincode, p.pincode]]
    : p.type === "prepaid" ? [[f.payment, "UPI / card"]]
    : [[f.rto, p.reason]];
  return <dl>{rows.map(([k, v]) => <div key={k} style={{ display: "contents" }}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>;
}
