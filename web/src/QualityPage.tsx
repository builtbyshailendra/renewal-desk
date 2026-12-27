import { useEffect, useRef, useState } from "react";
import { ask, useSample } from "./claude";
import type { Desk, Quality } from "./desk";
import { say } from "./terms";

type Share = { right: number; of: number; share: number };
type Results = { contracts: number; finder: Record<string, Record<"top_1" | "top_3" | "top_5", Share>>; automatic_found: Share; automatic_found_or_flagged: Share; false_alarms: Share; clear_and_right: Share; filled_in_right: Record<string, Share>; sent_to_a_person: Share };
type Answer = { renews: string; every: string | null; notice: string | null; first_term: string | null; first_end: string | null };
export type Study = { results: Results; first: Pick<Results, "automatic_found" | "false_alarms" | "clear_and_right" | "filled_in_right"> & { wrong_but_clear: string[] }; exam: { id: number; passages: string[]; answer: Answer }[] };
const FIELDS: Record<string, string> = { renews: "Whether it renews", every: "Length of each renewal", notice: "Notice period", first_term: "First term", start: "Start date" };

export function QualityPage({ desk, study }: { desk: Desk; study?: unknown }) {
  const [live, setLive] = useState<Quality | null>(null);
  useEffect(() => void desk.quality().then(setLive), [desk]);
  const s = study as Study | undefined;
  return (
    <main className="quality">
      {s && <>
        <section>
          <h1>On contracts it had never seen, it was sure {s.first.clear_and_right.of} times and right {s.first.clear_and_right.right}</h1>
          <p className="lead">On the contracts used to write its rules, it was sure 27 times and right 27. That is why a person confirms every deadline, however sure the system looks.</p>
          <div className="bars" role="img" aria-label="Share of confident answers that were fully right">
            <Bar name="Contracts it was built on" s={{ right: 27, of: 27, share: 1 }} />
            <Bar name="Unseen contracts, first try" s={s.first.clear_and_right} strong />
            <Bar name="The same ones, after fixing what went wrong" s={s.results.clear_and_right} />
          </div>
          <p>What went wrong on the first try:</p>
          <ul>{s.first.wrong_but_clear.map((x) => <li key={x}>{x}</li>)}</ul>
        </section>
        <section>
          <h2>What it's good at: finding the clause</h2>
          <p>Lawyers marked the renewal clause in {s.results.finder["Renewal Term"].top_3.of} of {s.results.contracts} unseen contracts. This is how often the right passage was among its first three.</p>
          <div className="bars">
            {Object.entries(s.results.finder).map(([q, v]) => <Bar key={q} name={({ "Renewal Term": "Renewal", "Notice Period To Terminate Renewal": "Notice period", "Expiration Date": "End of the term", "Agreement Date": "Signing date", "Effective Date": "Effective date" })[q] ?? q} s={v.top_3} />)}
          </div>
          <p>Of {s.first.automatic_found.of} contracts that renew by themselves, it read {s.first.automatic_found.right} on the first try. With the fixes in, it flags {s.results.automatic_found_or_flagged.right - s.results.automatic_found.right} more for a person and misses {s.results.automatic_found_or_flagged.of - s.results.automatic_found_or_flagged.right}. People have to look at {s.results.sent_to_a_person.right} contracts out of {s.results.sent_to_a_person.of}.</p>
        </section>
        <Exam study={s} />
      </>}
      <section>
        <h2>What people changed</h2>
        {!live || !live.reviewed ? <p className="quiet">Nobody has confirmed a contract yet. Each confirmation is also a test: it shows where the system read something wrong.</p> : <>
          <p>People have checked {live.reviewed} contract{live.reviewed > 1 ? "s" : ""}. This is how often they kept what the system had filled in.</p>
          <div className="bars">{Object.entries(live.agreed).map(([k, n]) => <Bar key={k} name={FIELDS[k] ?? k} s={{ right: n, of: live.reviewed, share: n / live.reviewed }} />)}</div>
          <p>Confident readings confirmed in a row without a correction: <b>{live.clear_in_a_row}</b>. At 100, it's worth asking whether the low-value ones still need a person.</p>
        </>}
      </section>
    </main>
  );
}

function Bar({ name, s, strong }: { name: string; s: Share; strong?: boolean }) {
  return <div className={strong ? "bar strong" : "bar"}><span>{name}</span><div><i style={{ width: `${s.share * 100}%` }} /></div><b>{s.right} of {s.of}</b></div>;
}

/** The same unseen contracts, read by Claude, scored against the lawyers' answers. */
function Exam({ study }: { study: Study }) {
  const sample = useSample();
  const [rows, setRows] = useState<Record<string, boolean | null>[]>([]);
  const [note, setNote] = useState("");
  const stop = useRef<AbortController | null>(null);
  useEffect(() => () => stop.current?.abort(), []);
  if (!sample) return null;
  const run = async () => {
    const control = (stop.current = new AbortController());
    setRows([]);
    setNote("running");
    for (const [i, q] of study.exam.entries()) {
      try {
        const got = await ask(sample, q.passages, control.signal);
        if (control.signal.aborted) return;
        const same = (field: "every" | "notice" | "first_term") => (q.answer[field] ? got[field] !== null && say(got[field]) === q.answer[field] : null);
        setRows((r) => [...r, { renews: got.renews === "automatic", every: same("every"), notice: same("notice"), first_term: q.answer.first_end ? null : same("first_term") }]);
      } catch (e) {
        if (!control.signal.aborted) setNote(`Stopped after ${i} contracts: ${(e as Error).message || "Claude didn't answer"}.`);
        return;
      }
    }
    setNote("");
  };
  const tally = (field: string): Share => { const known = rows.map((r) => r[field]).filter((x) => x !== null), right = known.filter(Boolean).length; return { right, of: known.length, share: known.length ? right / known.length : 0 }; };
  return (
    <section>
      <h2>Give Claude the same test</h2>
      <p>Claude reads the {study.exam.length} unseen contracts that renew by themselves, one at a time, and is scored against the lawyers' answers. It uses your own Claude account and stops when you say so.</p>
      {note === "running" ? <button onClick={() => { stop.current?.abort(); setNote(`Stopped after ${rows.length} contracts.`); }}>Stop ({rows.length} of {study.exam.length})</button> : <button className="main" onClick={() => void run()}>{rows.length ? "Run it again" : "Start the test"}</button>}
      {note && note !== "running" && <p role="status">{note}</p>}
      {rows.length > 0 && <div className="bars">
        {(["renews", "every", "notice", "first_term"] as const).map((f) => <div key={f} className="pair"><Bar name={`${FIELDS[f]}: Claude`} s={tally(f)} strong />{f !== "renews" && <Bar name="Rules, first try, all contracts" s={study.first.filled_in_right[f]} />}</div>)}
      </div>}
    </section>
  );
}
