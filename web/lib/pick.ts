export type Reason = { text: string; facts: number[]; kind: "data" | "web" | "judgment" };
export type Sector = { name: string; line: string; confidence: "low" | "medium" | "high"; why: Reason[]; against: Reason[]; companies: { id: string; name: string; does: string; why: string; raised: number; last: string; batch: string; url: string; web: boolean }[] };
export type Analyst = { id: "monet" | "seurat"; name: string; model: string; headline: string; sectors: Sector[]; facts: { n: number; text: string; url: string; state: "seen" | "closed"; kind: "data" | "web" }[]; looked_at: { companies: number; sectors: string[]; found: number; kept: number } };
type Stance = "invest" | "watch" | "pass";
export type Pick = { by: string; also: string; company: string; sector: string; why: string; memo: string; name: string; does: string; stage: { name: string; date: string } | null; views: { analyst: string; first: Stance; final: Stance; confidence: string; line: string }[] };
export type PickReport = { id: string; written_at: string; through: string; analysts: Analyst[]; picks: Pick[]; dropped: { by: string; name: string; why: string }[]; stopped: string; described: number; check: { sentences: number; removed: number; second_model: boolean }; ko: Record<string, string> };
/** One pick and what happened to the company since. Counted by the site from the followed companies, not told by a model. */
export type Track = { id: string; name: string; by: string; also: string; date: string; stance: Stance; memo: string | null; raised: number; news: { date: string; kind: string; title: string; url: string } | null; count: number; gone: string; known: boolean };
export const NAME: Record<string, string> = { monet: "Monet", seurat: "Seurat" };
