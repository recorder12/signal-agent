import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Period, Stat } from "./layer1";
import type { Source } from "./layer3";

export type Raise = {
  id: string; date: string; name: string; city: string; state: string; industry: string; founded: number; sold: number;
  why: ("large" | "young" | "rare")[]; usual: number; larger_than: number; compared_with: number; big_raises: number; url: string;
  note: { found: boolean; does?: string; technology?: string; investors?: string; sources?: { title: string; url: string }[] } | null;
};
export type Industry = { name: string; weekly: number[]; periods: Record<Period, { count: Stat; dollars: Stat }> };
export type Funding = {
  run_at: string; sources: { raises: Source }; collected: { new: number; left: number; next: string | null };
  through?: string; industries?: Industry[]; highlights?: Raise[];
};

const path = join(process.cwd(), "data", "funding.json");
const data: Funding | null = existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : null;
export const funding = data?.industries ? data : null;
