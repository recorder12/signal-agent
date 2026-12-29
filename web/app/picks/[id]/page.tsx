import { notFound } from "next/navigation";
import { PicksView } from "@/components/PicksView";
import { memoIds, pickReports, track } from "@/lib/picks";

type Props = { params: Promise<{ id: string }> };
export const dynamicParams = false;
export const generateStaticParams = () => (pickReports.length ? pickReports.map((r) => ({ id: r.id })) : [{ id: "none" }]);
export async function generateMetadata({ params }: Props) { return { title: `AI’s Picks, ${(await params).id}` }; }

export default async function Page({ params }: Props) {
  const { id } = await params, r = pickReports.find((x) => x.id === id);
  if (!r) notFound();
  return <PicksView r={r} memos={memoIds} track={track} older={pickReports.filter((x) => x.id !== id).map((x) => ({ id: x.id, date: x.written_at.slice(0, 10), names: x.picks.map((p) => p.name) }))} />;
}
