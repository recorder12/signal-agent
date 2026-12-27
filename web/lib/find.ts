// Shared by the search box in the header and the company page, so both always find the same companies.
export type Found = { id: string; name: string; ticker: string; does: string; layers: number[]; all: string };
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
