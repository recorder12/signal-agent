import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Period, Stat } from "./layer1";
import type { Source } from "./layer3";

export type Occupation = { name: string; latest: number; record: "rise" | "fall" | null; weekly: number[]; periods: Record<Period, Stat & { new_change: number | null }> };
export type Opening = { code: string; name: string; openings: number; month_change: number | null; yoy: number | null; yoy_3m: number | null; monthly: number[] };
export type Hiring = {
  run_at: string; sources: Record<"postings" | "ai" | "openings", Source>;
  postings: { through: string; rows: Occupation[] } | null;
  ai: Record<string, { through: string; share: number; quarter_ago: number; year_ago: number; weekly: number[] }> | null;
  openings: { month: string; rows: Opening[] } | null;
};

const path = join(process.cwd(), "data", "hiring.json");
export const hiring: Hiring | null = existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : null;
