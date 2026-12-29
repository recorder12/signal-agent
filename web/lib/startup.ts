// The short form of a startup, used by the search in the browser. Empty fields are missing.
export type Startup = {
  id: string; name: string; does?: string; place?: string; founded?: number; raised?: number; last?: string; cik?: string; raises?: [string, number, string][]; batch?: string; yc?: string; site?: string;
  grants?: { count: number; usd: number; last: string; agency: string }; patents?: number; topics?: { layer: number; name: string; page: string }[]; layers?: number[]; signs?: string[]; stage?: string; page?: boolean; followed?: boolean;
};
export const SIGNS: Record<string, string> = { new: "New raise", again: "Raised more than once", large: "Large for its industry", yc: "Y Combinator", grant: "US research grant", patent: "Patent applications", topic: "Works on a rising topic", layer: "Named by a layer" };
export const dollars = (n: number) => (n >= 1e9 ? `$${(n / 1e9).toFixed(1)}B` : n >= 1e6 ? `$${(n / 1e6).toFixed(1)}M` : `$${Math.round(n / 1e3)}K`);
export const secForm = (cik: string, id: string) => `https://www.sec.gov/Archives/edgar/data/${cik}/${id.replaceAll("-", "")}/${id}-index.htm`;
export const KINDS: Record<string, string> = { raise: "Raise", product: "Product", customer: "Customer", people: "People", partner: "Partner", legal: "Legal", acquired: "Bought", closed: "Closed", listed: "Listed", other: "News" };
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** "2026-05" and "2026-05-14" as a page would say it. */
export const shortDate = (d: string) => { const [y, m, day] = d.split("-"); return !m ? y : `${MONTHS[Number(m) - 1]} ${day ? `${Number(day)}, ` : ""}${y}`; };
export const siteOf = (url: string) => url.replace(/^https?:\/\/(www\.)?/, "").replace(/\/.*$/, "");
/** One firm can stand in both lists under a longer name. */
export const bare = (name: string) => name.toLowerCase().replace(/[^a-z0-9 ]+/g, "").replace(/ (inc|corp|corporation|co|llc|ltd)$/, "").trim();
