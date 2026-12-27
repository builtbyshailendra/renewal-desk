// What the screens need. Two versions do the work: `httpDesk` talks to the service, `demoDesk` runs in the page.
import { type Deadline, type Reading, deadline, localToday, sayDay } from "./terms";

export type Person = { name: string; role: "reader" | "reviewer" | "approver" };
export type Status = "to review" | "confirmed" | "no automatic renewal";
export type Contract = {
  id: number; name: string; title: string; status: Status; why_review: string | null; version: number; department: string | null; owner: string | null;
  yearly_value: number | null; reading: Reading; clear: boolean; confirmed: boolean; deadline: Deadline | null;
};
export type Piece = { start: number; text: string };
export type Decision = {
  id: number; contract_id: number; name: string; kind: "send notice" | "let it renew"; notice_by: string; letter: string | null; hash: string;
  status: "waiting" | "approved" | "refused"; requested_by: string; decided_by: string | null; reason: string | null; sent_at: string | null;
};
export type Line = { id: number; at: string; who: string; what: string; detail: Record<string, unknown> };
export type Opened = Contract & { pieces: Piece[]; as_read: Reading; history: Line[]; decisions: Decision[] };
export type Values = Pick<Reading, "every" | "times" | "notice" | "first_term" | "first_end" | "start"> & { renews: "automatic" | "by choice" | "not found" };
export type Quality = { reviewed: number; agreed: Record<string, number>; clear: number; clear_and_untouched: number; clear_in_a_row: number };

export interface Desk {
  demo: boolean;
  signIn(name: string, password: string): Promise<Person>;
  contracts(): Promise<Contract[]>;
  open(id: number): Promise<Opened>;
  confirm(id: number, version: number, values: Values): Promise<Opened>;
  propose(id: number, kind: Decision["kind"]): Promise<Decision>;
  decisions(): Promise<Decision[]>;
  decide(id: number, approve: boolean, hash: string, reason: string): Promise<void>;
  quality(): Promise<Quality>;
}

export function httpDesk(): Desk {
  let token = "";
  async function call<T>(path: string, body?: unknown): Promise<T> {
    const response = await fetch("/api" + path, {
      method: body === undefined ? "GET" : "POST",
      headers: { Authorization: `Bearer ${token}`, ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (!response.ok) {
      const detail = await response.json().then((j) => j.detail, () => null);
      throw new Error(typeof detail === "string" ? detail : `The server answered ${response.status}.`);
    }
    return response.json();
  }
  const opened = (c: Opened & { body: string }): Opened => ({ ...c, pieces: [{ start: 0, text: c.body }] });
  return {
    demo: false,
    async signIn(name, password) {
      const p = await call<Person & { token: string }>("/login", { name, password });
      token = p.token;
      return p;
    },
    contracts: () => call("/contracts"),
    open: async (id) => opened(await call(`/contracts/${id}`)),
    confirm: async (id, version, values) => opened(await call(`/contracts/${id}/confirm`, { version, ...values })),
    propose: (id, kind) => call(`/contracts/${id}/decisions`, { kind }),
    decisions: () => call("/decisions"),
    decide: async (id, approve, hash, reason) => void (await call(`/decisions/${id}`, { approve, hash, reason })),
    quality: () => call("/quality"),
  };
}

export type DemoContract = Omit<Contract, "deadline" | "clear" | "confirmed" | "version"> & { pieces: Piece[] };

/** The same rules as service.py, in memory. Nothing leaves the page, and a reload starts over. */
export function demoDesk(data: DemoContract[]): Desk & { me: Person } {
  const today = localToday();
  const all = data.map((c) => ({ ...c, version: 1, as_read: c.reading, done: null as Reading | null }));
  const decisions: (Decision & { version: number })[] = [];
  const lines: Line[] = [];
  const me: Person = { name: "Ana", role: "reviewer" };
  const now = () => new Date().toISOString();
  const log = (what: string, detail: Record<string, unknown>) => lines.push({ id: lines.length + 1, at: now(), who: me.name, what, detail });
  const find = (id: number) => all.find((c) => c.id === id)!;
  const view = (c: (typeof all)[number]): Contract => {
    const reading = c.done ?? c.as_read;
    return { ...c, reading, clear: reading.renews === "automatic" && !reading.doubts.length, confirmed: !!c.done, deadline: deadline(reading, today) };
  };
  const open = (id: number): Opened => {
    const c = find(id);
    return { ...view(c), pieces: c.pieces, as_read: c.as_read, history: lines.filter((l) => l.detail.contract === id), decisions: decisions.filter((d) => d.contract_id === id).reverse() };
  };
  return {
    demo: true, me,
    signIn: async () => me,
    contracts: async () => all.map(view).sort((a, b) => (a.deadline?.notice_by ?? "9").localeCompare(b.deadline?.notice_by ?? "9") || a.id - b.id),
    open: async (id) => open(id),
    async confirm(id, version, values) {
      const c = find(id);
      if (c.version !== version) throw new Error("Somebody changed this contract after you opened it. Look again.");
      const next: Reading = { ...c.as_read, ...values, doubts: [], reader: "person" };
      if (next.renews === "automatic" && next.every && next.times === null && !deadline(next, today)) throw new Error("A deadline can't be worked out from these values.");
      const corrected = (["renews", "every", "times", "notice", "first_term", "first_end", "start"] as const).filter((k) => JSON.stringify(next[k]) !== JSON.stringify(c.as_read[k]));
      c.done = next;
      c.version++;
      c.status = next.renews === "automatic" ? "confirmed" : "no automatic renewal";
      log("reading confirmed", { contract: id, corrected });
      return open(id);
    },
    async propose(id, kind) {
      const c = view(find(id));
      if (!c.deadline || c.status !== "confirmed") throw new Error("Confirm the reading first.");
      if (decisions.some((d) => d.contract_id === id && d.notice_by === c.deadline!.notice_by && d.status !== "refused")) throw new Error("There is already a decision for this deadline.");
      const clause = (c.reading.quotes.notice ?? c.reading.quotes.renewal)?.text.replace(/\s+/g, " ") ?? "";
      const letter = kind === "let it renew" ? null : `DRAFT FOR LEGAL REVIEW

Subject: Notice of non-renewal, ${c.name}

To whom it may concern,

We are writing about the agreement named above. We do not wish to renew it.

This is our written notice under the following clause:

"${clause}"

By our reading, the current term ends on ${sayDay(c.deadline.term_ends)}, and notice is due by ${sayDay(c.deadline.notice_by)}.

Please confirm in writing that you have received this notice, and that the agreement will end on that date.

Yours faithfully,
[Name and title of the signatory]`;
      const d = { id: decisions.length + 1, contract_id: id, name: c.name, kind, notice_by: c.deadline.notice_by, letter, hash: `v${c.version}`, version: c.version,
        status: "waiting" as const, requested_by: me.name, decided_by: null, reason: null, sent_at: null };
      decisions.push(d);
      log("decision proposed", { contract: id, kind });
      return d;
    },
    decisions: async () => decisions.map((d) => ({ ...d })).sort((a, b) => +(b.status === "waiting") - +(a.status === "waiting") || a.notice_by.localeCompare(b.notice_by)),
    async decide(id, approve, _hash, reason) {
      const d = decisions.find((x) => x.id === id)!;
      if (me.role !== "approver") throw new Error("This needs an approver. Switch to Ben at the top of the page.");
      if (d.requested_by === me.name) throw new Error("A second person has to approve your own proposal.");
      if (d.status !== "waiting") throw new Error(`${d.decided_by} already ${d.status} this.`);
      if (approve && find(d.contract_id).version !== d.version) throw new Error("The contract's reading changed after this was proposed. Refuse it and propose again.");
      Object.assign(d, { status: approve ? "approved" : "refused", decided_by: me.name, reason, sent_at: approve && d.letter ? now() : null });
      log(approve ? "decision approved" : "decision refused", { contract: d.contract_id, reason });
    },
    async quality() {
      const last = (id: number) => lines.findLast((l) => l.what === "reading confirmed" && l.detail.contract === id)?.id ?? 0;
      const done = all.filter((c) => c.done).sort((a, b) => last(a.id) - last(b.id)), same = (k: keyof Reading) => done.filter((c) => JSON.stringify(c.as_read[k]) === JSON.stringify(c.done![k])).length;
      const clear = done.filter((c) => c.as_read.renews === "automatic" && !c.as_read.doubts.length);
      const keys = ["renews", "every", "notice", "first_term", "start", "times", "first_end"] as const;
      const kept = clear.map((c) => keys.every((k) => JSON.stringify(c.as_read[k]) === JSON.stringify(c.done![k])));
      return { reviewed: done.length, agreed: Object.fromEntries(keys.slice(0, 5).map((k) => [k, same(k)])), clear: clear.length,
        clear_and_untouched: kept.filter(Boolean).length, clear_in_a_row: kept.length - 1 - kept.lastIndexOf(false) };
    },
  };
}
