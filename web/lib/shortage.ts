import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Source } from "./layer3";

export type Way = "worse" | "steady" | "easing" | "mixed";
export type Numbers = { kind: "price" | "orders" | "factories"; series: string; name: string; year: number; quarter?: number; months?: number; full?: number; beats: number; way: Way; line: number[] };
type Link = { title: string; url: string };
export type Bottleneck = {
  name: string; plain: string; since: string; voices?: Record<"worse" | "steady" | "easing", number>; places: ("numbers" | "companies" | "news")[]; way: Way; said_by: number; numbers: Numbers[];
  companies: { company: string; ticker: string; form: string; date: string; url: string; item: string; side: "buyer" | "seller"; way: Way; quote: string }[];
  news: { item: string; says: string; kind: string; date: string; title: string; url: string }[];
  note: { at: string; why: string; source: Link | null; suppliers: { company: string; ticker: string; does: string; source: Link }[]; next: { item: string; because: string; source: Link }[] } | null;
  solvers: { kind: string; name: string; what: string; href: string; url: string | null; how: string }[];
};
export type Shortage = {
  run_at: string; note: string; sources: Record<string, Source>; bottlenecks: Bottleneck[]; starting: Omit<Numbers, "kind">[];
  numbers: Record<"prices" | "orders" | "factories", { month: string; followed: number; all_prices_year?: number } | null>;
  filings: { found: number; left: number; days: number }; news: { at: string; pages: number };
};
const path = join(process.cwd(), "data", "shortage.json");
export const shortage: Shortage | null = existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : null;
export const WAY: Record<Way, string> = { worse: "Getting worse", steady: "No clear change", easing: "Easing", mixed: "Signs disagree" };
export const WAY_TONE: Record<Way, string> = { worse: "down", steady: "soft", easing: "up", mixed: "soft" };
