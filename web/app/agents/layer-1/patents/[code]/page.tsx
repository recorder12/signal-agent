import { When } from "@/components/Guide";
import Link from "@/components/Link";
import { notFound } from "next/navigation";
import { FieldTrends } from "@/components/Trends";
import { Warning } from "@/components/Warning";
import { classes, words } from "@/lib/patents";

type Props = { params: Promise<{ code: string }> };
export const dynamicParams = false;
export const generateStaticParams = () => (classes.length ? classes.map((f) => ({ code: f.code })) : [{ code: "none" }]);
const find = async (params: Props["params"]) => { const { code } = await params; return classes.find((f) => f.code === code); };
export async function generateMetadata({ params }: Props) { return { title: (await find(params))?.name ?? "Class" }; }

export default async function Page({ params }: Props) {
  const f = await find(params);
  if (!f) notFound();
  return (
    <>
      <Warning agents={["Patents"]} />
      <section className="lead">
        <p><Link href="/layer-1/patents">Patents</Link> <span className="soft">class {f.code}, published through {f.through}</span></p>
        <h1>{f.name}</h1>
        <When id="patents" />
        <p>What is rising and falling inside this class, counted only in its own applications.</p>
        {f.note && <p className="note">{f.note}</p>}
      </section>
      <FieldTrends keywords={f.keywords} words={words} />
    </>
  );
}
