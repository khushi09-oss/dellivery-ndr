// Types and calls for docs/api.md. `npm run dev:mock` swaps the network for src/mocks.

export type Lang = "en" | "hinglish" | "hi" | "ta";
export type ReasonCode = "CUSTOMER_NOT_REACHABLE" | "FUTURE_DELIVERY_REQUESTED" | "ADDRESS_ISSUE" | "COD_NOT_READY" | "CUSTOMER_REFUSED";
export type State = "contacted" | "collecting" | "confirming" | "writing" | "resolved" | "failed" | "human" | "closed" | "opted_out";
export type AttentionReason = "no_reply" | "write_unknown" | "desk_active" | "change_requested" | null;
export type Sender = "customer" | "agent" | "desk" | "system";

export interface Message { id: string; sender: Sender; text: string; at: string; intent?: string }
export type Pending =
  | { type: "reattempt"; date: string; slot: "morning" | "afternoon" | "evening" }
  | { type: "address"; line1: string; landmark: string; city: string; pincode: string }
  | { type: "prepaid" }
  | { type: "rto"; reason?: string } // the chat gets no reason; ops may
  | null;
export interface QuickReply { label: string; value: string }

export interface Chat {
  conversation_id: string; brand: string; language: Lang; state: State;
  messages: Message[]; quick_replies: QuickReply[] | null; pending: Pending;
}

export interface ListItem {
  conversation_id: string; awb: string; brand: string; reason_code: ReasonCode; language: Lang; state: State;
  customer_first_name: string; phone_masked: string; last_message_at: string;
  needs_attention: boolean; attention_reason: AttentionReason; source: "eval" | "demo" | "live"; read_only: boolean;
}

export interface TimelineEvent { type: string; detail: string | null; at: string } // the server sends null when a step has no note (TAKEOVER, HANDBACK, …)
export interface Detail {
  conversation_id: string; source: ListItem["source"]; read_only: boolean; state: State; language: Lang; pending: Pending;
  customer_first_name: string; phone_masked: string; needs_attention: boolean; attention_reason: AttentionReason;
  shipment: { awb: string; brand: string; reason_code: ReasonCode; courier_remark: string; attempt_no: number; cod_amount: number; payment_mode: string };
  messages: Message[]; timeline: TimelineEvent[];
}

export interface Metrics {
  contacted: number; replied: number; resolved: number; rescued: number; rescued_pct: number;
  median_minutes_to_resolve: number | null; cost_inr_total: number; cost_per_rescue_inr: number | null;
}

export interface Filters { state?: string; reason_code?: string; brand?: string; language?: string; needs_attention?: boolean }

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) { super(message); }
}

export const MOCK = import.meta.env.MODE === "mock";

async function call<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method, credentials: "same-origin", headers: body === undefined ? undefined : { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) };
  let res: Response;
  try {
    res = MOCK ? await (await import("./mocks/server")).mockFetch(method, path, body) : await fetch(path, init);
  } catch {
    throw new ApiError(0, "NETWORK", "No connection");
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data?.error?.code ?? "UNKNOWN", data?.error?.message ?? res.statusText);
  return data as T;
}

const qs = (f: Filters) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(f)) if (v !== undefined && v !== "" && v !== false) p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
};
const id = (s: string) => encodeURIComponent(s);

export const api = {
  chat: (cid: string) => call<Chat>("GET", `/api/chat/${id(cid)}`),
  send: (cid: string, text: string) => call<Chat>("POST", `/api/chat/${id(cid)}/messages`, { text }),
  login: (passcode: string) => call<void>("POST", "/api/ops/login", { passcode }),
  list: (f: Filters) => call<{ items: ListItem[] }>("GET", `/api/ops/conversations${qs(f)}`),
  detail: (cid: string) => call<Detail>("GET", `/api/ops/conversations/${id(cid)}`),
  takeover: (cid: string) => call<Detail>("POST", `/api/ops/conversations/${id(cid)}/takeover`),
  handback: (cid: string) => call<Detail>("POST", `/api/ops/conversations/${id(cid)}/handback`),
  deskSend: (cid: string, text: string) => call<Detail>("POST", `/api/ops/conversations/${id(cid)}/messages`, { text }),
  metrics: (f: Filters) => call<Metrics>("GET", `/api/ops/metrics${qs(f)}`),
  startDemo: (reason_code: ReasonCode, language: Lang) => call<{ conversation_id: string }>("POST", "/api/demo/conversations", { reason_code, language }),
  demoInfo: () => call<{ ops_passcode: string | null }>("GET", "/api/demo/info"),
};
