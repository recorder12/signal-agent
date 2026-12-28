import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Source } from "./layer3";

export type Signal = { layer: number; kind: string; text: string; date: string; url: string; page: string };
export type Company = { id: string; name: string; ticker: string; cik: number | null; listed: boolean; does: string; first: string; layers: number[]; apart: number; signals: Signal[]; review: "new" | "approved"; exchange?: string; listing?: string };
export type Companies = { run_at: string; sources: Record<string, Source>; signals: number; companies: Company[] };
const path = join(process.cwd(), "data", "companies.json");
export const companies: Companies | null = existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : null;
