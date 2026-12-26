import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import type { FigureData } from "@/components/Figure";

type Row = { name: string; plain?: string; now: number; change: number | null; yoy?: number | null };
type Field = { name: string; papers_in_4_weeks: number; change: number | null; yoy: number | null };
export type Report = {
  id: string; through: string; written_at: string; headline: string; summary: string[];
  sections: { title: string; paragraphs: string[]; figure?: string }[]; figures?: FigureData[]; more_figures?: string[]; doubts: string[]; watch: string[];
  check: { second_model: boolean; sentences: number; removed: number };
  tables: { rising: Row[]; falling: Row[]; categories: Field[] };
};

const folder = join(process.cwd(), "data", "reports");
export const reports: Report[] = existsSync(folder)
  ? readdirSync(folder).filter((f) => f.endsWith(".json")).sort().reverse().map((f) => JSON.parse(readFileSync(join(folder, f), "utf8")))
  : [];
