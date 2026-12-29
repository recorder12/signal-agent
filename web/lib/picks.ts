import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { open } from "./memos";
import type { PickReport, Track } from "./pick";
import { profileOf } from "./startups";

const folder = join(process.cwd(), "data", "picks");
// "2026-12-31-r2" was written after "2026-12-31", so the moment decides and not the name.
export const pickReports: PickReport[] = existsSync(folder) ? readdirSync(folder).filter((f) => f.endsWith(".json")).map((f) => JSON.parse(readFileSync(join(folder, f), "utf8"))).sort((a: PickReport, b: PickReport) => b.written_at.localeCompare(a.written_at)) : [];
/** A memo that the owner took off the site has no link any more. */
export const memoIds = open.map((m) => m.id);
export const track: Track[] = pickReports.flatMap((r) => r.picks.map((p) => {
  const date = r.written_at.slice(0, 10), firm = profileOf(p.company), later = (firm?.events ?? []).filter((e) => e.date > date);
  return { id: p.company, name: p.name, by: p.by, also: p.also, date, stance: p.views.find((v) => v.analyst === p.by)!.final, memo: memoIds.includes(p.memo) ? p.memo : null, raised: (firm?.record?.raises ?? []).filter((x) => x.date > date).reduce((a, x) => a + x.sold, 0),
    news: later[0] ? { date: later[0].date, kind: later[0].kind, title: later[0].title, url: later[0].url } : null, count: later.length, gone: later.find((e) => ["acquired", "closed", "listed"].includes(e.kind))?.kind ?? "", known: Boolean(firm) };
}));
