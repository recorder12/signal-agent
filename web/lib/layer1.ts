import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Source } from "./layer3";

export type Period = "week" | "month" | "quarter" | "year";
export type Stat = { now: number; before: number; change: number | null; year_ago?: number; yoy?: number | null };
export type Category = { code: string; name: string; periods: Record<Period, Stat>; weekly: number[] };
export type Keyword = {
  phrase: string; name: string; kind: string; plain: string; also: string[]; now: number; before: number;
  change: number | null; yoy?: number | null; weekly: number[]; example: { title: string; url: string } | null;
};
export type Verdict = { is_signal: boolean; stage: string; quote: string; reason: string; quote_verified: boolean };
export type Evidence = { kind: "count" | "paper" | "filing"; title?: string; text: string; url: string };
export type Checked = {
  name: string; tag: string; level: string; note: string; final: Verdict | null;
  opinions: Partial<Record<"primary" | "second" | "judge", Verdict>>; evidence: Evidence[];
};
export type Layer1 = {
  version: number; run_at: string; checked_at: string | null; sources: Record<string, Source>; checked: Record<string, Checked>;
  papers: { through: string; weeks: string[]; categories: Category[]; keywords: Record<Period, { rising: Keyword[]; falling: Keyword[] }>; note: string } | null;
};

// The file appears with the first real run. Until then the page says so.
const path = join(process.cwd(), "data", "layer_1.json");
const data: Layer1 | null = existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : null;
export const layer1 = data?.papers ? data : null;
