import { useEffect, useState } from "react";
import type { Go } from "./App";
import type { Decision, Desk, Person } from "./desk";
import { sayDay } from "./terms";

export function DecisionsPage({ desk, me, go, changed }: { desk: Desk; me: Person; go: Go; changed: () => void }) {
  const [all, setAll] = useState<Decision[] | null>(null);
  const [errors, setErrors] = useState<Record<number, string>>({});
  const load = () => desk.decisions().then(setAll);
  useEffect(() => void load(), [me]);
  const decide = (d: Decision, approve: boolean) => desk.decide(d.id, approve, d.hash, approve ? "" : "refused on screen")
    .then(async () => { setErrors({}); await load(); changed(); }, (e: Error) => setErrors({ [d.id]: e.message }));
  return (
    <main className="decisions">
      <h1>Decisions</h1>
      <p className="lead">One person proposes, another approves. Only then does one letter go to the legal team.</p>
      {all && !all.length && <p className="quiet">Nothing is waiting. Open a contract, confirm what was read, and propose what should happen. <button onClick={() => go("year")}>Go to the year ahead</button></p>}
      {all?.map((d) => (
        <article key={d.id} className={d.status}>
          <header>
            <h2><a href={`#c${d.contract_id}`} onClick={() => go(`c${d.contract_id}`)}>{d.name}</a></h2>
            <p>{d.kind === "send notice" ? "Send notice" : "Let it renew"} by <b>{sayDay(d.notice_by)}</b>. {d.requested_by} proposed it.</p>
          </header>
          {d.letter && <details open={d.status === "waiting"}><summary>The letter</summary><pre>{d.letter}</pre></details>}
          {d.status === "waiting" ? (
            <div className="row">
              <button className="main" onClick={() => void decide(d, true)}>Approve</button>
              <button onClick={() => void decide(d, false)}>Refuse</button>
              {me.role !== "approver" && <span className="quiet">{desk.demo ? "Switch to Ben at the top to approve this." : "An approver has to do this."}</span>}
            </div>
          ) : <p><b>{d.decided_by} {d.status} it.</b> {d.status === "approved" && d.letter && (desk.demo ? "In the real service, the letter now goes to the legal team." : d.sent_at ? "The letter was handed to the mail gateway." : "The letter is queued.")}</p>}
          {errors[d.id] && <p className="problem" role="alert">{errors[d.id]}</p>}
        </article>
      ))}
    </main>
  );
}
