import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Source } from "./layer3";

export type Highlight = { id: string; company: string; form: string; date: string; topic: string; what: string; importance: "high" | "medium"; quote: string; url: string; items?: string[] | null; also?: string[] };
export type Topic = { id: string; name: string; phrases: string[] };
export type Filings = {
  run_at: string; sources: { filings: Source }; topics: Topic[]; highlights: Highlight[];
  days: { date: string; filings: number; unread: number; matched: number; shown: number }[];
  judged: { read: number; shown: number; failed: number; left: number };
};

const path = join(process.cwd(), "data", "filings.json");
export const filings: Filings | null = existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : null;
