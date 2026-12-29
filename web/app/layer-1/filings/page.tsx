import { Meaning } from "@/components/Meaning";
import { Fold } from "@/components/Fold";
import { When } from "@/components/Guide";
import { FilingList } from "@/components/FilingList";
import { Sub } from "@/components/Sub";
import { Warning } from "@/components/Warning";
import { filings } from "@/lib/filings";
import { Tiles } from "@/components/Tiles";
import { day, num } from "@/lib/layer3";

export const metadata = { title: "Company filings" };
const FORM = "https://github.com/recorder12/signal-agent/actions/workflows/filing-keywords.yml";

export default function Page() {
  const f = filings;
  const read = f?.days.reduce((n, d) => n + d.filings, 0) ?? 0;
  return (
    <>
      <Sub here="filings" />
      <Warning agents={["Filings"]} />
      <section className="lead">
        <h1>Company filings</h1>
        <Meaning id="filings" />
        {f && <Tiles rows={[{ label: "High importance", value: f.highlights.filter((h) => h.importance === "high").length }, { label: "Listed", value: f.highlights.length }, { label: "Filings read", value: num(read), small: `on ${f.days.length} days` }]} />}
        {f ? <p className="note">{f.sources.filings.status === "ok" ? "Up to date" : "Source error, showing last good data"}, checked {day(f.sources.filings.checked_at)}. {num(read)} filings read on {f.days.length} days. {f.highlights.length} listed.{f.judged.failed > 0 && ` ${num(f.judged.failed)} could not be judged and will be tried again.`}{f.judged.left > 0 && ` ${num(f.judged.left)} are still waiting to be judged.`}</p>
          : <p><b>Not running yet.</b> The first list appears after the first run.</p>}
        <When id="filings"><p>Every new 8-K, 10-Q, 10-K and S-1 is searched for the keywords at the bottom of this page. Gemini and Claude are asked separately, and a filing is listed only if both see a real event.</p></When>
      </section>
      {f && <FilingList highlights={f.highlights} topics={f.topics} />}
      {f && <Fold title="Keywords" side={`${f.topics.length} groups`}>
        <ul className="plain">{f.topics.map((t) => <li key={t.id}><b>{t.name}:</b> {t.phrases.join(", ")}</li>)}</ul>
        <p><a href={FORM}>Add or remove keywords</a> (owner only). New keywords are also searched in the last 10 days.</p>
      </Fold>}
    </>
  );
}
