import { useEffect, useMemo, useRef, useState } from "react";
import type { Go } from "./App";
import { AskClaude } from "./claude";
import type { Desk, Opened, Person, Piece, Values } from "./desk";
import { deadline, localToday, type Period, type Quote, sayDay } from "./terms";
import { money } from "./YearPage";

type Props = { desk: Desk; id: number; me: Person; go: Go; changed: () => void };
const NAMES: Record<string, string> = { renewal: "Renewal", notice: "Notice", first_term: "First term", start: "Start" };

export function ContractPage({ desk, id, me, go, changed }: Props) {
  const [c, setC] = useState<Opened | null>(null);
  const [error, setError] = useState("");
  const [focus, setFocus] = useState("renewal");
  const load = () => desk.open(id).then(setC, (e: Error) => setError(e.message));
  useEffect(() => void load(), [id]);
  if (!c) return <main><p className={error ? "problem" : "quiet"}>{error || "Opening the contract…"}</p></main>;
  const act = (work: Promise<unknown>) => work.then(async () => { setError(""); await load(); changed(); }, (e: Error) => setError(e.message));
  const open = c.decisions.find((d) => d.status !== "refused");
  return (
    <main className="contract">
      <div className="title">
        <h1>{c.name}</h1>
        <p>{[c.owner && `Owner: ${c.owner}`, c.department, c.yearly_value !== null && `${money(c.yearly_value)} a year`].filter(Boolean).join(", ") || "Not in the customer's register"}</p>
      </div>
      <Paper pieces={c.pieces} quotes={c.reading.quotes} focus={focus} />
      <aside>
        <Check key={c.version} c={c} may={me.role !== "reader"} focus={setFocus} save={(v) => act(desk.confirm(c.id, c.version, v))} />
        {error && <p className="problem" role="alert">{error}</p>}
        {c.status === "confirmed" && c.deadline && !open && (
          <section>
            <h2>What should happen?</h2>
            <p className="quiet">You propose it. A second person has to approve.</p>
            <div className="row">
              <button className="main" disabled={me.role === "reader"} onClick={() => act(desk.propose(c.id, "send notice"))}>Send notice</button>
              <button disabled={me.role === "reader"} onClick={() => act(desk.propose(c.id, "let it renew"))}>Let it renew</button>
            </div>
          </section>
        )}
        {open && (
          <section>
            <h2>{open.kind === "send notice" ? "Send notice" : "Let it renew"}: {open.status}</h2>
            <p>{open.requested_by} proposed it. {open.decided_by ? `${open.decided_by} ${open.status} it.` : "It is waiting for a second person."}</p>
            <button onClick={() => go("decisions")}>Go to decisions</button>
          </section>
        )}
        {desk.demo && <AskClaude c={c} />}
        {c.history.length > 0 && (
          <details>
            <summary>History</summary>
            <ul>{c.history.map((l) => <li key={l.id}>{l.at.slice(0, 16).replace("T", " ")} {l.who}: {l.what}{Array.isArray(l.detail.corrected) && l.detail.corrected.length > 0 && `, corrected ${l.detail.corrected.join(", ").replaceAll("_", " ")}`}</li>)}</ul>
          </details>
        )}
      </aside>
    </main>
  );
}

/** The contract itself, with the evidence highlighted. */
function Paper({ pieces, quotes, focus }: { pieces: Piece[]; quotes: Record<string, Quote>; focus: string }) {
  const box = useRef<HTMLElement>(null);
  const spans = useMemo(() => Object.entries(quotes).map(([name, q]) => ({ name, ...q })).sort((a, b) => a.start - b.start || b.end - a.end), [quotes]);
  useEffect(() => {
    const mark = box.current?.querySelector<HTMLElement>(`[data-q~="${focus}"]`);
    if (mark && box.current) box.current.scrollTo({ top: mark.offsetTop - 90, behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth" });
  }, [focus, quotes]);
  if (!pieces.length) return <article className="paper" ref={box}><p className="quiet">Nothing in this contract looked like a renewal clause.</p></article>;
  return (
    <article className="paper" ref={box} tabIndex={0} aria-label="Contract text">
      {pieces.map((p) => {
        const end = p.start + p.text.length, cuts = new Set([p.start, end]);
        for (const s of spans) for (const x of [s.start, s.end]) if (x > p.start && x < end) cuts.add(x);
        const at = [...cuts].sort((a, b) => a - b);
        return (
          <div key={p.start} className="piece">
            {p.start > 0 && <p className="gap">…</p>}
            {at.slice(0, -1).map((from, i) => {
              const text = p.text.slice(from - p.start, at[i + 1] - p.start), names = spans.filter((s) => s.start <= from && s.end >= at[i + 1]).map((s) => s.name);
              return names.length ? <mark key={from} data-q={names.join(" ")} className={names.includes(focus) ? "on" : ""} title={names.map((n) => NAMES[n]).join(", ")}>{text}</mark> : <span key={from}>{text}</span>;
            })}
          </div>
        );
      })}
    </article>
  );
}

function Check({ c, may, focus, save }: { c: Opened; may: boolean; focus: (q: string) => void; save: (v: Values) => void }) {
  const r = c.reading;
  const [v, setV] = useState<Values>({ renews: r.renews === "unclear" ? "automatic" : r.renews, every: r.every, times: r.times, notice: r.notice, first_term: r.first_term, first_end: r.first_end, start: r.start });
  const set = <K extends keyof Values>(k: K, x: Values[K]) => setV((old) => ({ ...old, [k]: x }));
  const d = deadline(v, localToday());
  const seen = (q: string) => ({ onFocus: () => focus(q) });
  const mode = v.first_end !== null ? "date" : "length";
  return (
    <section className="check">
      <div className={d && d.days_left <= 31 ? "answer urgent" : "answer"}>
        {v.renews !== "automatic" ? <p><b>No deadline</b> It doesn't renew by itself.</p>
          : d ? <><p>Last day to say no</p><b>{sayDay(d.notice_by)}</b><p>{d.days_left === 1 ? "tomorrow" : `${d.days_left} days from today`}</p></>
          : <p><b>No deadline yet</b> Fill in what's missing.</p>}
      </div>
      {!c.confirmed && r.doubts.length > 0 && <div className="doubts"><h2>Check these first</h2><ul>{r.doubts.map((x) => <li key={x}>{x}</li>)}</ul></div>}
      <form onSubmit={(e) => { e.preventDefault(); save(v.renews === "automatic" ? v : { ...v, every: null, times: null, notice: null }); }}>
        <fieldset disabled={!may}>
          <label {...seen("renewal")}>Does it renew?
            <select id="renews" value={v.renews} onChange={(e) => set("renews", e.target.value as Values["renews"])}>
              <option value="automatic">Yes, by itself</option><option value="by choice">Only if somebody asks</option><option value="not found">No</option>
            </select>
          </label>
          {v.renews === "automatic" && <>
            <Length id="every" label="Each time for" value={v.every} set={(p) => set("every", p)} seen={seen("renewal")} />
            <label {...seen("renewal")}>How many times<input id="times" type="number" min={1} placeholder="No limit" value={v.times ?? ""} onChange={(e) => set("times", e.target.value ? Number(e.target.value) : null)} /></label>
            <Length id="notice" label="Notice before the end" value={v.notice} set={(p) => set("notice", p)} seen={seen("notice" in r.quotes ? "notice" : "renewal")} />
            <label {...seen("first_term")}>The first term is given as
              <select id="mode" value={mode} onChange={(e) => (e.target.value === "date" ? setV({ ...v, first_end: v.first_end ?? localToday(), first_term: null }) : setV({ ...v, first_end: null }))}>
                <option value="length">A length</option><option value="date">An end date</option>
              </select>
            </label>
            {mode === "date" ? <label {...seen("first_term")}>It ends on<input id="first_end" type="date" value={v.first_end ?? ""} onChange={(e) => set("first_end", e.target.value || null)} /></label> : <>
              <Length id="first_term" label="First term" value={v.first_term} set={(p) => set("first_term", p)} seen={seen("first_term" in r.quotes ? "first_term" : "renewal")} />
              <label {...seen("start")}>It starts on<input id="start" type="date" value={v.start ?? ""} onChange={(e) => set("start", e.target.value || null)} /></label></>}
          </>}
        </fieldset>
        {d && <details open><summary>How the date is worked out</summary><ol>{d.steps.map((s) => <li key={s}>{s}</li>)}</ol></details>}
        <button className="main" disabled={!may || (v.renews === "automatic" && !d)}>{c.confirmed ? "Save the correction" : "Confirm"}</button>
        {!may && <p className="quiet">You can look, but a reviewer has to confirm.</p>}
      </form>
    </section>
  );
}

function Length({ id, label, value, set, seen }: { id: string; label: string; value: Period | null; set: (p: Period | null) => void; seen: { onFocus: () => void } }) {
  const years = value?.unit === "month" && value.count % 12 === 0;
  const unit = value ? (years ? "year" : value.unit) : "year", count = value ? (years ? value.count / 12 : value.count) : "";
  const put = (n: string, u: string) => set(Number(n) > 0 ? { count: Number(n) * (u === "year" ? 12 : 1), unit: u === "day" ? "day" : "month" } : null);
  return (
    <div className="length" role="group" aria-label={label} {...seen}>
      <span>{label}</span>
      <input id={id} type="number" min={1} aria-label={`${label}, number`} value={count} placeholder="?" onChange={(e) => put(e.target.value, unit)} />
      <select id={`${id}-unit`} aria-label={`${label}, unit`} value={unit} onChange={(e) => put(String(count), e.target.value)}>
        <option value="day">days</option><option value="month">months</option><option value="year">years</option>
      </select>
    </div>
  );
}
