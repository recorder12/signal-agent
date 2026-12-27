import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Source } from "./layer3";

export type Stage = "early" | "spreading" | "hot" | "fading" | "watch" | "quiet";
export type Riser = { phrase: string; name: string; plain: string; now: number; before: number; change: number | null; streak: number; threads: number; weekly: number[]; example: { title: string; url: string } | null };
export type Topic = {
  phrase: string; name: string; plain: string; also?: string[]; score: number; history: number[]; stage: Stage; streak: number; joined: string[]; people: number;
  parts: Record<"communities" | "streak" | "steady" | "experts" | "public", number>;
  path: { community: string; since: string; now: boolean; people: number; streak: number }[];
  experts: { expert: string; at: string; title: string; url: string }[]; expert_count: number;
  wikipedia: string | null; views: number[] | null; public_growth: number | null; public_checked: boolean;
  builders: { now: number; before: number } | null; gates: Record<"appeared" | "lasted" | "crossed" | "built", boolean | null>; signal: boolean; jackpot: boolean;
};
export type Community = { id: string; name: string; about: string; url: string };
type Tally = { found: number; stayed: number; false_alarms: number; faded: number; right: number; all: number; balanced: number; same_size_pairs: number | null };
export type Spread = {
  run_at: string; loading: boolean; through?: string; compared_weeks?: number; note?: string;
  sources: Record<string, Source & { weeks: number; note?: string }>; communities: Community[];
  experts: { name: string; field: string; url: string; status: string }[];
  rising?: Record<string, Riser[]>; topics?: Topic[];
  backtest: { passed: boolean; read_at: string; ages: Record<"26" | "52", { rule: Tally; size_alone: Tally }>; practice: Record<"26" | "52", Tally>; rows: { name: string; from: string; stayed: boolean; said_26: boolean; said_52: boolean; weekly: number[] }[] } | null;
};

const path = join(process.cwd(), "data", "spread.json");
export const spread: Spread | null = existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : null;
