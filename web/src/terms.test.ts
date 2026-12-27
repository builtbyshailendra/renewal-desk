import { readFileSync } from "node:fs";
import { expect, test } from "vitest";
import { deadline, type Reading } from "./terms";

type Case = { today: string; reading: Reading; deadline: [string, string, number] | null };
const cases: Case[] = JSON.parse(readFileSync(new URL("../../tests/deadline_cases.json", import.meta.url), "utf8"));

test.each(cases.map((c, i) => [i, c] as const))("case %i gives the same deadline as Python", (_, c) => {
  const d = deadline(c.reading, c.today);
  expect(d && [d.notice_by, d.term_ends, d.renewal_number]).toEqual(c.deadline);
});
