import { Meaning } from "@/components/Meaning";
import { Fold } from "@/components/Fold";
import { When } from "@/components/Guide";
import { Warning } from "@/components/Warning";
import Link from "@/components/Link";
import { Sub } from "@/components/Sub";
import { Planned } from "@/components/Planned";
import { Trends } from "@/components/Trends";
import { fields, layer1, type Checked } from "@/lib/layer1";
import { anchor } from "@/lib/anchor";
import { num, pct, tone } from "@/lib/format";
import { Hot } from "@/components/Mark";
import { Tiles } from "@/components/Tiles";
import { day } from "@/lib/layer3";

export const metadata = { title: "Technology" };

const LABEL = { ok: "Up to date", pending: "Waiting for first run", source_error: "Source error, showing last good data" } as const;
const WHO = { primary: "Gemini", second: "Claude", judge: "Third opinion" } as const;

function Judged({ r }: { r: Checked }) {
  const v = r.final;
  const answer = v ? (v.is_signal ? `${r.level} signal, ${v.stage}` : "Not a real change")
    : r.tag === "Disputed" ? "The models disagree" : r.tag === "No verified quote" || r.tag === "No supported reason" ? "Not shown as a signal" : "Not judged";
  const source = v?.quote_verified ? r.evidence.find((e) => e.kind !== "count" && e.text.toLowerCase().includes(v.quote.toLowerCase())) : undefined;
  return (
    <details id={anchor("judged", r.name)} className="line-item judged"><summary><b>{r.name}</b><span><span className={`tag ${v?.is_signal ? "k-raise" : r.tag === "Disputed" ? "k-people" : ""}`}>{answer}</span></span><span className="soft">{r.tag}</span></summary>
      <div className="inside">
        {v?.reason && <p className="big-text"><Hot>{v.reason}</Hot></p>}
        {v?.is_signal && source && <blockquote>{v.quote} <a href={source.url}>{source.title}</a></blockquote>}
        <ul className="plain">
          {(["primary", "second", "judge"] as const).map((k) => r.opinions[k] && (
            <li key={k}><b>{WHO[k]}:</b> {r.opinions[k]!.is_signal ? `real change, ${r.opinions[k]!.stage}` : "not a real change"}. {r.opinions[k]!.reason}</li>
          ))}
          {r.note && <li>{r.note}</li>}
          {r.evidence.map((e, i) => <li key={i}>{e.kind === "count" ? e.text : <>{e.kind === "paper" ? "Paper" : "Filing"}: <a href={e.url}>{e.title}</a></>}</li>)}
        </ul>
      </div>
    </details>
  );
}

export default function Page() {
  if (!layer1?.papers) return <Planned n={1} />;
  const { papers, checked, sources } = layer1;
  const rank = (r: Checked) => (r.final?.is_signal ? 0 : r.tag === "Disputed" ? 1 : 2);
  const judged = Object.values(checked).sort((a, b) => rank(a) - rank(b));
  const all = papers.categories.find((c) => c.code === "ALL")?.periods.month, real = judged.filter((r) => r.final?.is_signal);
  const top = papers.keywords.month.rising.filter((k) => real.some((r) => r.name === k.name)).sort((a, b) => (b.change ?? 0) - (a.change ?? 0))[0];
  return (
    <>
      <Sub here="papers" />
      <Warning agents={["Layer 1", "Cross-check"]} />
      <section className="lead">
        <h1>Technology</h1>
        <Meaning id="papers" />
        <Tiles rows={[top ? { label: "Fastest rise that held up", value: top.name, small: <><b className="up">{pct(top.change)}</b> in four weeks</> } : { label: "Rises that held up", value: "None now" }, { label: "Rises that look real", value: `${real.length} of ${judged.length}`, small: "read by Gemini and Claude" }, all && { label: "New papers, 4 weeks", value: num(all.now), small: <span className={tone(all.change)}>{pct(all.change)}</span> }, { label: "Fields with their own page", value: fields.length }]} />
        <p className="note">{LABEL[sources.papers.status]}. Weeks through {papers.through}, checked {day(sources.papers.checked_at)}.</p>
        <When id="papers"><p>Every new paper is read, sorted by field and counted. No topic is chosen in advance. {papers.note}</p></When>
      </section>
      <section>
        <div className="head"><h2>Is the rise real?</h2><p className="note">Gemini and Claude each read the {judged.length} largest rises. Open a row for their reasons.</p></div>
        <div className="items">{judged.map((r) => <Judged key={r.name} r={r} />)}</div>
      </section>
      {fields.length > 0 && <Fold title="Look inside a field" side={`${fields.length} fields`}><p className="chips">{fields.map((f) => <Link key={f.code} href={`/layer-1/${f.code}`}>{f.name}</Link>)}</p></Fold>}
      <Trends categories={papers.categories} keywords={papers.keywords} fields={fields.map((f) => f.code)} />
    </>
  );
}
