import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import type { Source } from "./layer3";

export type Period = "week" | "month" | "quarter" | "year";
export type Stat = { now: number; before: number; change: number | null; year_ago?: number; yoy?: number | null };
export type Category = { code: string; name: string; periods: Record<Period, Stat>; weekly: number[] };
export type Keyword = {
  phrase: string; name: string; kind: string; plain: string; also: string[]; now: number; before: number;
  change: number | null; yoy?: number | null; weekly: number[]; everywhere?: number | null; example: { title: string; url: string } | null;
  who?: { name: string; count: number }[]; one?: boolean; in_papers?: { now: number; change: number | null } | null;
};
export type Moves = Record<Period, { rising: Keyword[]; falling: Keyword[] }>;
export type Field = { code: string; name: string; through: string; keywords: Moves; note: string };
export type Verdict = { is_signal: boolean; stage: string; quote: string; reason: string; quote_verified: boolean };
export type Evidence = { kind: "count" | "paper" | "filing"; title?: string; text: string; url: string };
export type Checked = {
  name: string; tag: string; level: string; note: string; final: Verdict | null;
  opinions: Partial<Record<"primary" | "second" | "judge", Verdict>>; evidence: Evidence[];
};
export type Layer1 = {
  version: number; run_at: string; checked_at: string | null; sources: Record<string, Source>; checked: Record<string, Checked>; fields?: { code: string; name: string }[];
  papers: { through: string; weeks: string[]; categories: Category[]; keywords: Record<Period, { rising: Keyword[]; falling: Keyword[] }>; note: string } | null;
};

// The file appears with the first real run. Until then the page says so.
const path = join(process.cwd(), "data", "layer_1.json");
const data: Layer1 | null = existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : null;
export const layer1 = data?.papers ? data : null;

const folder = join(process.cwd(), "data", "fields");
export const fields: Field[] = existsSync(folder)
  ? readdirSync(folder).filter((f) => f.endsWith(".json")).map((f) => JSON.parse(readFileSync(join(folder, f), "utf8")) as Field).sort((a, b) => a.name.localeCompare(b.name))
  : [];
