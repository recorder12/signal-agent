// Shared by the search box in the header and the company page, so both always find the same companies.
import { bare, type Startup } from "./startup";

export type Found = { id: string; name: string; ticker: string; does: string; layers: number[]; all: string; page?: string };
export const wordsOf = (text: string) => text.toLowerCase().split(/\s+/).filter(Boolean);
export const matches = (all: string, words: string[]) => words.every((w) => all.includes(w));
export const textOf = (c: { name: string; ticker: string; does: string; signals: { kind: string; text: string }[] }) =>
  `${c.name} ${c.ticker} ${c.does} ${c.signals.map((s) => `${s.kind} ${s.text}`).join(" ")}`.toLowerCase();
/** What it does, or what a layer said if nobody looked that up. */
export const about = (c: { does: string; signals: { text: string }[] }) => c.does || c.signals[0]?.text || "";
/** A name or ticker that starts with the text comes before a company that only mentions it. */
export const near = (c: { name: string; ticker: string }, text: string) => {
  const t = text.trim().toLowerCase();
  return !t ? 0 : c.ticker.toLowerCase() === t ? 3 : c.name.toLowerCase().startsWith(t) ? 2 : c.name.toLowerCase().includes(t) ? 1 : 0;
};
/** Every word that a startup can be found by. */
export const wordsIn = (s: Startup) => `${s.name} ${s.does ?? ""} ${s.place ?? ""} ${s.batch ?? ""} ${s.stage ?? ""} ${(s.topics ?? []).map((t) => t.name).join(" ")} private startup`.toLowerCase();
/** A firm in both lists is shown once, as a startup, because that row knows more about it. */
export const without = <T extends { name: string }>(companies: T[], startups: Startup[]) => { const twice = new Set(startups.map((s) => bare(s.name))); return companies.filter((c) => !twice.has(bare(c.name))); };
export const asFound = (s: Startup): Found => ({ id: `s-${s.id}`, name: s.name, ticker: s.stage ?? "Private", does: s.does ?? s.place ?? "", layers: s.layers ?? [], all: wordsIn(s), page: s.page ? `/memos/${s.id}` : undefined });
