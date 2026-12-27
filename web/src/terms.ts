// The same sum as src/renewal_desk/terms.py. Both are tested on tests/deadline_cases.json.

export type Period = { count: number; unit: "day" | "month" };
export type Quote = { start: number; end: number; text: string };
export type Renews = "automatic" | "by choice" | "unclear" | "not found";
export type Reading = {
  renews: Renews; every: Period | null; times: number | null; notice: Period | null; first_term: Period | null;
  first_end: string | null; start: string | null; quotes: Record<string, Quote>; doubts: string[]; score: number; reader: string;
};
export type Deadline = { notice_by: string; term_ends: string; days_left: number; steps: string[]; renewal_number: number };

const DAY = 86_400_000;
export const toDay = (iso: string) => Date.parse(iso + "T00:00:00Z");
export const toIso = (t: number) => new Date(t).toISOString().slice(0, 10);
export const localToday = () => { const d = new Date(); return toIso(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate())); };

export function after(p: Period, start: number, times = 1): number {
  const n = p.count * times;
  if (p.unit === "day") return start + n * DAY;
  const d = new Date(start), month = d.getUTCMonth() + n;
  const last = new Date(Date.UTC(d.getUTCFullYear(), month + 1, 0)).getUTCDate();
  return Date.UTC(d.getUTCFullYear(), month, Math.min(d.getUTCDate(), last));
}

export function say(p: Period | null): string {
  if (!p) return "not found";
  const years = p.unit === "month" && p.count % 12 === 0;
  const n = years ? p.count / 12 : p.count, unit = years ? "year" : p.unit;
  return `${n} ${unit}${n === 1 ? "" : "s"}`;
}

const MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
export function sayDay(iso: string | number): string {
  const d = new Date(typeof iso === "string" ? toDay(iso) : iso);
  return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
}

export function deadline(r: Pick<Reading, "renews" | "every" | "times" | "notice" | "first_term" | "first_end" | "start">, today: string): Deadline | null {
  if (r.renews !== "automatic") return null;
  const now = toDay(today), steps: string[] = [];
  let anniversary: number;
  if (r.first_end) {
    anniversary = toDay(r.first_end) + DAY;
    steps.push(`The first term ends on ${sayDay(r.first_end)}.`);
  } else if (r.start && r.first_term) {
    anniversary = after(r.first_term, toDay(r.start));
    steps.push(`Started ${sayDay(r.start)}. The first term is ${say(r.first_term)}.`);
  } else return null;
  for (let n = 0; n <= 2000; n++) {
    if (n && (!r.every || r.every.count <= 0 || (r.times !== null && n > r.times))) return null;
    const ends = (n && r.every ? after(r.every, anniversary, n) : anniversary) - DAY;
    const by = r.notice ? after({ ...r.notice, count: -r.notice.count }, ends) : ends;
    if (by < now) continue;
    if (n) steps.push(`It has renewed ${n} time${n > 1 ? "s" : ""}, ${say(r.every)} each time.`);
    steps.push(`The current term ends on ${sayDay(ends)}.`);
    steps.push(r.notice ? `Notice is due ${say(r.notice)} before that.` : "No notice period was found, so this is the last day of the term.");
    return { notice_by: toIso(by), term_ends: toIso(ends), days_left: Math.round((by - now) / DAY), steps, renewal_number: n };
  }
  return null;
}
