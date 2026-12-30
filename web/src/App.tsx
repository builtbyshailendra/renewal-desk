import { useCallback, useEffect, useState } from "react";
import { ContractPage } from "./ContractPage";
import type { Contract, Desk, Person } from "./desk";
import { DecisionsPage } from "./DecisionsPage";
import { QualityPage } from "./QualityPage";
import { YearPage } from "./YearPage";

export type Go = (to: string) => void;
type Props = { desk: Desk; people?: Person[]; switchTo?: (p: Person) => void; first: Person | null; study?: unknown };

export function App({ desk, people, switchTo, first, study }: Props) {
  const [me, setMe] = useState(first);
  const [at, setAt] = useState(() => location.hash.slice(1) || "year");
  const [contracts, setContracts] = useState<Contract[] | null>(null);
  const [waiting, setWaiting] = useState(0);
  const [error, setError] = useState("");

  const refresh = useCallback(() => Promise.all([desk.contracts(), desk.decisions()])
    .then(([c, d]) => { setContracts(c); setWaiting(d.filter((x) => x.status === "waiting").length); setError(""); })
    .catch((e: Error) => setError(e.message)), [desk]);
  useEffect(() => { if (me) void refresh(); }, [me, refresh]);
  useEffect(() => {
    const moved = () => setAt(location.hash.slice(1) || "year");
    addEventListener("hashchange", moved);
    return () => removeEventListener("hashchange", moved);
  }, []);
  const go: Go = (to) => { location.hash = to; setAt(to); scrollTo(0, 0); };

  if (!me) return <SignIn desk={desk} done={setMe} />;
  const tabs = [["year", "Year ahead"], ["decisions", waiting ? `Decisions (${waiting})` : "Decisions"], ["quality", "How good is it?"]];
  const id = Number(at.match(/^c(\d+)$/)?.[1]);
  return (
    <>
      <header className="top">
        <a className="brand" href="#year" onClick={() => go("year")}>Renewal Desk</a>
        <nav aria-label="Pages">
          {tabs.map(([key, label]) => <a key={key} href={`#${key}`} aria-current={at === key || (key === "year" && id) ? "page" : undefined} onClick={() => go(key)}>{label}</a>)}
        </nav>
        {people && switchTo ? (
          <label className="who">You are
            <select id="person" value={me.name} onChange={(e) => { const p = people.find((x) => x.name === e.target.value)!; switchTo(p); setMe({ ...p }); }}>
              {people.map((p) => <option key={p.name} value={p.name}>{p.name}, {p.role}</option>)}
            </select>
          </label>
        ) : <span className="who">{me.name}, {me.role}</span>}
      </header>
      {error && <p className="problem band" role="alert">{error} <button onClick={() => void refresh()}>Try again</button></p>}
      {id ? <ContractPage key={id} desk={desk} id={id} me={me} go={go} changed={refresh} />
        : at === "decisions" ? <DecisionsPage desk={desk} me={me} go={go} changed={refresh} />
        : at === "quality" ? <QualityPage desk={desk} study={study} />
        : <YearPage contracts={contracts} go={go} />}
      {desk.demo && (
        <footer>
          <p>The contracts are real and public: the <a href="https://www.atticusprojectai.org/cuad" target="_blank" rel="noreferrer">CUAD</a> dataset by The Atticus Project, CC BY 4.0. The customer, the owners and all money values are made up. Dates assume that nobody has ended a contract. Everything you do here stays in this page, and a reload starts over.</p>
          <p>Made by <a href="https://builtbyshailendra.github.io/">Shailendra Singh</a>. <a href="https://github.com/builtbyshailendra/renewal-desk">The code and all papers of the project</a>, from the first talk to the handover, are on GitHub.</p>
        </footer>
      )}
    </>
  );
}

function SignIn({ desk, done }: { desk: Desk; done: (p: Person) => void }) {
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  return (
    <main className="signin">
      <form onSubmit={(e) => { e.preventDefault(); desk.signIn(name, password).then(done, (x: Error) => setError(x.message)); }}>
        <h1>Renewal Desk</h1>
        <label>Name<input id="name" autoComplete="username" value={name} onChange={(e) => setName(e.target.value)} required /></label>
        <label>Password<input id="password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required /></label>
        {error && <p className="problem" role="alert">{error}</p>}
        <button className="main">Sign in</button>
      </form>
    </main>
  );
}
