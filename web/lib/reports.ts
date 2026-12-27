import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import type { FigureData } from "@/components/Figure";

type Row = { name: string; plain?: string; now: number; change: number | null; yoy?: number | null };
type Field = { name: string; papers_in_4_weeks: number; change: number | null; yoy: number | null };
export type View = { view: string; because: string; background?: string; source?: { title: string; url: string } };
export type Chapter = { layer: number; name: string; title: string; updates: string[]; changes: string[]; insights: View[]; figures?: string[] };
export type Report = {
  id: string; through: string; written_at: string; headline: string; summary: string[]; figures?: FigureData[]; doubts: string[]; watch: string[];
  // Reports since December 27, 2026
  chapters?: Chapter[]; trends?: { title: string; text: string; layers: number[] }[]; insights?: View[];
  companies?: { name: string; why: string; ticker: string | null; layers: number[]; signals: string[] }[]; missing?: { layer: number; name: string; why: string }[]; ko?: Record<string, string>;
  // Reports before
  sections?: { title: string; paragraphs: string[]; figure?: string }[]; more_figures?: string[];
  check: { second_model: boolean; sentences: number; removed: number };
  tables: { rising: Row[]; falling: Row[]; categories: Field[] };
};

const folder = join(process.cwd(), "data", "reports");
/** Newest first. Every report that was ever written stays here. */
export const reports: Report[] = existsSync(folder)
  ? readdirSync(folder).filter((f) => f.endsWith(".json")).map((f) => JSON.parse(readFileSync(join(folder, f), "utf8")) as Report).sort((a, b) => b.written_at.localeCompare(a.written_at))
  : [];
