import { Fold } from "@/components/Fold";
import { tone } from "@/lib/format";
import { Hot } from "@/components/Mark";
import { Figure } from "@/components/Figure";
import { GuideTable } from "@/components/Guide";
import Link from "@/components/Link";
import { Warning } from "@/components/Warning";
import { notFound } from "next/navigation";
import { num, pct } from "@/lib/layer3";
import { ReportLanguage } from "@/components/ReportLanguage";
import { ReportView, type Lang } from "@/components/ReportView";
import { reports, type Report } from "@/lib/reports";

type Props = { params: Promise<{ id: string }> };
export const dynamicParams = false;
export const generateStaticParams = () => (reports.length ? reports.map((r) => ({ id: r.id })) : [{ id: "none" }]);
export async function generateMetadata({ params }: Props) { return { title: `Weekly report ${(await params).id}` }; }

function Table({ title, count, rows }: { title: string; count: string; rows: { name: string; n: number; change: number | null; yoy?: number | null }[] }) {
  if (!rows.length) return null;
  return (
    <Fold title={title}><div className="scroll"><table>
      <thead><tr><th></th><th>{count}</th><th>Change</th><th>Year on year</th></tr></thead>
      <tbody>{rows.map((r) => <tr key={r.name}><td>{r.name}</td><td>{num(r.n)}</td><td className={tone(r.change)}>{pct(r.change)}</td><td className={tone(r.yoy)}>{pct(r.yoy)}</td></tr>)}</tbody>
    </table></div></Fold>
  );
}

function Lead({ r, lang }: { r: Report; lang: Lang }) {
  const t = (x: string) => (lang === "ko" ? r.ko?.[x] ?? x : x);
  return (
    <section className="lead">
      <p><Link href="/reports">All reports</Link> <span className="soft">{r.id}, data through {r.through}</span></p>
      <h1>{t(r.headline)}</h1>
      <ul className="points">{r.summary.map((x) => <li key={x}><Hot>{t(x)}</Hot></li>)}</ul>
      <a className="download" href={`/reports/signal-agent-${r.id}${lang === "ko" ? "-ko" : ""}.pdf`} download>{lang === "ko" ? "PDF 내려받기" : "Download PDF"}</a>
    </section>
  );
}

export default async function Page({ params }: Props) {
  const { id } = await params;
  const r = reports.find((x) => x.id === id);
  if (!r) notFound();
  const figure = (id?: string) => { const f = r.figures?.find((x) => x.id === id); return f && <Figure key={f.id} f={f} />; };
  const words = (rows: typeof r.tables.rising) => rows.map((x) => ({ name: x.name, n: x.now, change: x.change, yoy: x.yoy }));
  return (
    <>
      <Warning agents={["Weekly report"]} />
      {r.chapters ? <ReportLanguage en={<><Lead r={r} lang="en" /><ReportView r={r} lang="en" /></>} ko={r.ko && Object.keys(r.ko).length > 0 ? <><Lead r={r} lang="ko" /><ReportView r={r} lang="ko" /></> : null} /> : <>
        <Lead r={r} lang="en" />
        <section className="report">
          {r.sections?.map((s) => <div key={s.title}><h2>{s.title}</h2>{s.paragraphs.map((p) => <p key={p}>{p}</p>)}{figure(s.figure)}</div>)}
          {(r.more_figures?.length ?? 0) > 0 && <div><h2>More charts</h2>{r.more_figures!.map((id) => figure(id))}</div>}
          {r.doubts.length > 0 && <div><h2>What could make this wrong</h2><ul>{r.doubts.map((d) => <li key={d}>{d}</li>)}</ul></div>}
          {r.watch.length > 0 && <div><h2>What to check next</h2><ul>{r.watch.map((d) => <li key={d}>{d}</li>)}</ul></div>}
        </section>
      </>}
      <Fold title="How to read the sources"><p>They do not speak about the same moment.</p><GuideTable /></Fold>
      <Table title="Keywords rising" count="Papers, 4 weeks" rows={words(r.tables.rising)} />
      <Table title="Keywords falling" count="Papers, 4 weeks" rows={words(r.tables.falling)} />
      <Table title="Research fields" count="Papers, 4 weeks" rows={r.tables.categories.map((c) => ({ name: c.name, n: c.papers_in_4_weeks, change: c.change, yoy: c.yoy }))} />
      <section><p className="note">Code checked every number. {r.check.second_model ? "Gemini checked every sentence that states a fact." : "The second model was unavailable, so sentences were not cross-checked."} Sentences removed by these checks: {r.check.removed}. This is not investment advice.</p></section>
    </>
  );
}
