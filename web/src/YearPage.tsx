import { useMemo, useState } from "react";
import type { Go } from "./App";
import type { Contract } from "./desk";
import { localToday, sayDay, toDay } from "./terms";

const pounds = new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP", maximumFractionDigits: 0 });
export const money = (n: number | null) => (n === null ? "" : pounds.format(n));
const FILTERS = [["soon", "Soonest first"], ["read", "Needs reading"], ["confirmed", "Confirmed"], ["all", "All contracts"]] as const;

export function YearPage({ contracts, go }: { contracts: Contract[] | null; go: Go }) {
  const [filter, setFilter] = useState<(typeof FILTERS)[number][0]>("soon");
  const [search, setSearch] = useState("");
  const [shown, setShown] = useState(40);
  const list = useMemo(() => (contracts ?? []).filter((c) => {
    if (search && !`${c.name} ${c.title} ${c.owner} ${c.department}`.toLowerCase().includes(search.toLowerCase())) return false;
    return filter === "all" || (filter === "soon" ? c.deadline && c.status !== "no automatic renewal" : filter === "confirmed" ? c.status === "confirmed" : c.status === "to review" && !c.deadline);
  }), [contracts, filter, search]);
  if (!contracts) return <main><p className="quiet">Opening the contracts…</p></main>;

  const year = contracts.filter((c) => c.deadline && c.deadline.days_left <= 365);
  const month = year.filter((c) => c.deadline!.days_left <= 31), unchecked = month.filter((c) => c.status === "to review");
  const cost = month.reduce((sum, c) => sum + (c.yearly_value ?? 0), 0);
  const most = Math.max(...year.map((c) => c.yearly_value ?? 0), 1);
  const now = toDay(localToday()), first = new Date(now);
  const months = Array.from({ length: 13 }, (_, i) => Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + i, 1)).filter((t) => t > now && t < now + 365 * 864e5);
  return (
    <main>
      <section className="planner">
        <h1>{month.length ? `The last day to say no to ${month.length} contract${month.length > 1 ? "s" : ""} falls in the next 31 days` : "No deadline falls in the next 31 days"}</h1>
        <p>{cost > 0 && <>Together they cost {money(cost)} a year. </>}{unchecked.length ? `Nobody has checked ${unchecked.length === month.length ? "any" : unchecked.length} of them yet.` : month.length ? "All of them have been checked." : ""}</p>
        <div className="strip" role="group" aria-label="Deadlines in the next twelve months">
          {months.map((t) => <span key={t} className="month" style={{ left: `${((t - now) / 864e5 / 365) * 99}%` }}>{sayDay(t).split(" ")[1]}</span>)}
          {year.map((c) => (
            <button key={c.id} className={c.status === "confirmed" ? "tick done" : "tick"} onClick={() => go(`c${c.id}`)}
              style={{ left: `${(c.deadline!.days_left / 365) * 99}%`, height: `${26 + 74 * Math.sqrt((c.yearly_value ?? 0) / most)}%` }}
              title={`${c.name}\n${sayDay(c.deadline!.notice_by)}${c.yearly_value ? `, ${money(c.yearly_value)} a year` : ""}`} aria-label={`${c.name}, ${sayDay(c.deadline!.notice_by)}`} />
          ))}
        </div>
        <p className="key"><i className="tick" /> not checked yet <i className="tick done" /> confirmed by a person. Taller means it costs more.</p>
      </section>

      <section className="list">
        <div className="tools">
          <div className="filters" role="group" aria-label="Which contracts">
            {FILTERS.map(([key, label]) => <button key={key} aria-pressed={filter === key} onClick={() => { setFilter(key); setShown(40); }}>{label}</button>)}
          </div>
          <input id="search" type="search" placeholder="Find a contract or owner" aria-label="Find a contract or owner" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        {filter === "read" && <p className="quiet">These look like they renew, but a deadline can't be worked out from the text alone. Something is blacked out, missing or unusual.</p>}
        <table>
          <thead><tr><th>Last day to say no</th><th>Contract</th><th>Owner</th><th className="num">A year</th><th>State</th></tr></thead>
          <tbody>
            {list.slice(0, shown).map((c) => (
              <tr key={c.id} onClick={() => go(`c${c.id}`)}>
                <td className="when">{c.deadline ? <><b>{sayDay(c.deadline.notice_by)}</b><small className={c.deadline.days_left <= 31 ? "urgent" : ""}>{c.deadline.days_left === 0 ? "today" : `${c.deadline.days_left} ${c.deadline.days_left === 1 ? "day" : "days"} left`}</small></> : <span className="quiet">Not known</span>}</td>
                <td><a href={`#c${c.id}`} onClick={(e) => { e.stopPropagation(); go(`c${c.id}`); }}>{c.name}</a></td>
                <td>{c.owner ?? <span className="quiet">Not in the register</span>}</td>
                <td className="num">{money(c.yearly_value)}</td>
                <td><State c={c} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        {!list.length && <p className="quiet">{search ? "No contract matches. Try fewer letters." : filter === "confirmed" ? "Nothing is confirmed yet. Open a contract and check what was read." : "Nothing here."}</p>}
        {list.length > shown && <button onClick={() => setShown(shown + 100)}>Show more ({list.length - shown})</button>}
      </section>
    </main>
  );
}

function State({ c }: { c: Contract }) {
  if (c.status === "confirmed") return <span className="state done">Confirmed</span>;
  if (c.status === "to review") return <span className="state">{c.why_review === "spot check" ? "Spot check" : c.clear ? "Check it" : `Check it: ${c.reading.doubts.length} doubt${c.reading.doubts.length === 1 ? "" : "s"}`}</span>;
  return <span className="quiet">{c.reading.renews === "by choice" ? "Renews only if you ask" : "No automatic renewal"}</span>;
}
