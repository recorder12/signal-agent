import raw from "@/data/layer_c.json";

export type Sector = {
  code: string; name: string; applications_3m: number; share_pct: number | null;
  yoy_1m: number | null; yoy_3m: number | null; yoy_12m: number | null;
  employer_yoy_3m: number | null; previous_yoy_3m: number | null;
  diverging: boolean; direction_changed: boolean;
  monthly: { month: string; applications: number }[];
};
export type CtRow = { code: string; name: string; before: number; now: number; yoy: number };
export type Source = { status: "ok" | "pending" | "source_error"; checked_at: string | null; message?: string };
type LayerC = {
  run_at: string; sources: Record<string, Source>;
  census: { latest_month: string; sectors: Sector[] } | null;
  connecticut: { from: string; to: string; rising: CtRow[]; falling: CtRow[] } | null;
};

export const layerC = raw as unknown as LayerC;
export const sectors = layerC.census?.sectors.filter((s) => s.code !== "TOTAL" && s.code !== "NONAICS") ?? [];
export const total = layerC.census?.sectors.find((s) => s.code === "TOTAL");

export const pct = (v: number | null | undefined) =>
  v == null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}%`;
export const num = (v: number) => v.toLocaleString("en-US");
export const day = (iso: string | null) =>
  iso ? new Date(iso).toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric", timeZone: "America/New_York" }) : "not yet";

export function periodLabel(latest: string) {
  const [y, m] = latest.split("-").map(Number);
  const f = (n: number) => new Date(Date.UTC(y, n, 1)).toLocaleDateString("en-US", { month: "short", timeZone: "UTC" });
  return `${f(m - 3)}–${f(m - 1)} ${y}`;
}
