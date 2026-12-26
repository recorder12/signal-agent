import { When } from "@/components/Guide";
import { Warning } from "@/components/Warning";
import Link from "next/link";
import { Sub } from "@/components/Sub";
import { Planned } from "@/components/Planned";
import { Trends } from "@/components/Trends";
import { fields, layer1, type Checked } from "@/lib/layer1";
import { day } from "@/lib/layer3";

export const metadata = { title: "Technology" };

const LABEL = { ok: "Up to date", pending: "Waiting for first run", source_error: "Source error, showing last good data" } as const;
const WHO = { primary: "Gemini", second: "Claude", judge: "Third opinion" } as const;

function Judged({ r }: { r: Checked }) {
  const v = r.final;
  const answer = v ? (v.is_signal ? `${r.level} signal, ${v.stage}` : "Not a real change")
    : r.tag === "Disputed" ? "The models disagree" : r.tag === "No verified quote" ? "Not shown as a signal" : "Not judged";
  const source = v?.quote_verified ? r.evidence.find((e) => e.kind !== "count" && e.text.toLowerCase().includes(v.quote.toLowerCase())) : undefined;
  return (
    <article className="theme">
      <h3>{r.name}</h3>
      <p className="verdict"><b>{answer}</b> · {r.tag}</p>
      {v && <p>{v.reason || "The written reason was removed because it said more than the evidence."}</p>}
      {v?.is_signal && source && <blockquote>{v.quote} <a href={source.url}>{source.title}</a></blockquote>}
      <details><summary>What each model said, and the evidence</summary>
        <ul className="plain">
          {(["primary", "second", "judge"] as const).map((k) => r.opinions[k] && (
            <li key={k}><b>{WHO[k]}:</b> {r.opinions[k]!.is_signal ? `real change, ${r.opinions[k]!.stage}` : "not a real change"}. {r.opinions[k]!.reason}</li>
          ))}
          {r.note && <li>{r.note}</li>}
          {r.evidence.map((e, i) => <li key={i}>{e.kind === "count" ? e.text : <>{e.kind === "paper" ? "Paper" : "Filing"}: <a href={e.url}>{e.title}</a></>}</li>)}
        </ul>
      </details>
    </article>
  );
}

export default function Page() {
  if (!layer1?.papers) return <Planned n={1} />;
  const { papers, checked, sources } = layer1;
  const rank = (r: Checked) => (r.final?.is_signal ? 0 : r.tag === "Disputed" ? 1 : 2);
  const judged = Object.values(checked).sort((a, b) => rank(a) - rank(b));
  return (
    <>
      <Sub here="papers" />
      <Warning agents={["Layer 1", "Cross-check"]} />
      <section className="lead">
        <h1>Technology</h1>
        <p>Every new paper on arXiv is read, sorted by field and counted. No topic is chosen in advance.</p>
        <ul className="sources"><li><b>Papers</b> {LABEL[sources.papers.status]} · weeks through {papers.through} · checked {day(sources.papers.checked_at)}</li></ul>
        <When id="papers" />
        {papers.note && <p className="note">{papers.note}</p>}
      </section>
      {fields.length > 0 && <section><h2>Look inside a field</h2><p className="chips">{fields.map((f) => <Link key={f.code} href={`/layer-1/${f.code}`}>{f.name}</Link>)}</p></section>}
      <Trends categories={papers.categories} keywords={papers.keywords} fields={fields.map((f) => f.code)} />
      <section>
        <h2>Is the rise real?</h2>
        <p>Gemini and Claude read papers and company filings for the {judged.length} largest rises of the month, separately.</p>
        <div className="themes">{judged.map((r) => <Judged key={r.name} r={r} />)}</div>
      </section>
    </>
  );
}
