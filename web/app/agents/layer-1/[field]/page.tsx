import Link from "@/components/Link";
import { notFound } from "next/navigation";
import { FieldTrends } from "@/components/Trends";
import { Warning } from "@/components/Warning";
import { fields } from "@/lib/layer1";

type Props = { params: Promise<{ field: string }> };
export const dynamicParams = false;
export const generateStaticParams = () => (fields.length ? fields.map((f) => ({ field: f.code })) : [{ field: "none" }]);
const find = async (params: Props["params"]) => { const { field } = await params; return fields.find((f) => f.code === field); };
export async function generateMetadata({ params }: Props) { return { title: (await find(params))?.name ?? "Field" }; }

export default async function Page({ params }: Props) {
  const f = await find(params);
  if (!f) notFound();
  return (
    <>
      <Warning agents={["Layer 1", "Cross-check"]} />
      <section className="lead">
        <p><Link href="/layer-1">Technology</Link> <span className="soft">arXiv {f.code}, weeks through {f.through}</span></p>
        <h1>{f.name}</h1>
        <p>What is rising and falling inside this field, counted only in its own papers.</p>
        {f.note && <p className="note">{f.note}</p>}
      </section>
      <FieldTrends keywords={f.keywords} />
    </>
  );
}
