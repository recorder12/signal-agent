import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import type { Words } from "@/components/Trends";
import type { Category, Field, Moves, Stat } from "./layer1";
import type { Source } from "./layer3";

export type Company = { name: string } & Stat;
export type Patents = {
  run_at: string; sources: { patents: Source }; through?: string; categories?: Category[]; keywords?: Moves; note?: string;
  companies?: Record<"quarter" | "year", Company[]>; fields?: { code: string; name: string }[];
};

const path = join(process.cwd(), "data", "patents.json");
const data: Patents | null = existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : null;
export const patents = data?.keywords ? data : null;

const folder = join(process.cwd(), "data", "patent_fields");
export const classes: Field[] = existsSync(folder)
  ? readdirSync(folder).filter((f) => f.endsWith(".json")).map((f) => JSON.parse(readFileSync(join(folder, f), "utf8")) as Field).sort((a, b) => a.name.localeCompare(b.name))
  : [];

export const words: Words = {
  noun: "Applications", sent: "Patent applications published", all: "all applications", groups: "Technology classes", group: "Class", base: "/layer-1/patents",
  counted: "Every phrase in every title and abstract is counted, except stock words of patent claims. Change is corrected for the total number of applications. “Most from” counts the last four weeks. A rise that only returns to the level of a year ago is left out, because large companies are often published in waves.",
  about: "Classes are the official ones (CPC), with shortened names. An application counts once, in its main class. Semiconductor classes that were split in 2025 and 2026 are counted together, so the split does not look like growth.",
};
