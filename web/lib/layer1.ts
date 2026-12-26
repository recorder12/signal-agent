import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Source } from "./layer3";

export type Move = { now: number; expected: number; change_pct: number | null; z: number };
export type Verdict = { is_signal: boolean; stage: string; quote: string; reason: string; quote_verified: boolean };
export type Evidence = { kind: "count" | "paper" | "filing"; title?: string; text: string; url: string };
export type Checked = {
  tag: string; level: string; note: string; final: Verdict | null;
  opinions: Partial<Record<"primary" | "second" | "judge", Verdict>>; evidence: Evidence[];
};
type Counts = { from: string; to: string; total?: number; themes: Record<string, Move> };
export type Layer1 = {
  run_at: string; checked_at: string | null; sources: Record<string, Source>;
  themes: { id: string; name: string; domain: string }[];
  papers: Counts | null; filings: Counts | null; checked: Record<string, Checked>;
  discovery: { from: string; to: string; papers: number; phrases: { phrase: string; papers: number; usual: number; example: { title: string; url: string } }[] } | null;
};

// The file appears with the first real run. Until then the page says so.
const path = join(process.cwd(), "data", "layer_1.json");
export const layer1: Layer1 | null = existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : null;
