import { PicksView } from "@/components/PicksView";
import { Warning } from "@/components/Warning";
import { memoIds, pickReports, track } from "@/lib/picks";

export const metadata = { title: "AI’s Picks", description: "Every week two AI analysts look for sectors, then for young companies in them, and bring memos." };
const olderThan = (id: string) => pickReports.filter((x) => x.id !== id).map((x) => ({ id: x.id, date: x.written_at.slice(0, 10), names: x.picks.map((p) => p.name) }));

export default function Page() {
  const r = pickReports[0];
  return <><Warning agents={["AI's Picks"]} />{r ? <PicksView r={r} memos={memoIds} track={track} older={olderThan(r.id)} /> : <section className="lead"><h1>AI’s Picks</h1><p>Two AI analysts, Monet and Seurat, are writing their first report.</p></section>}</>;
}
