// Used by pages built on the server and by parts that run in the browser.
export const pct = (v?: number | null) => (v == null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}%`);
export const num = (v: number) => v.toLocaleString("en-US");
export const tone = (v?: number | null) => (v == null || v === 0 ? "" : v > 0 ? "up" : "down");
