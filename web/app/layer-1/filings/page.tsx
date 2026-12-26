import { When } from "@/components/Guide";
import { FilingList } from "@/components/FilingList";
import { Sub } from "@/components/Sub";
import { Warning } from "@/components/Warning";
import { filings } from "@/lib/filings";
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
        <p>Every new 8-K, 10-Q, 10-K and S-1 at the SEC is searched for the keywords below. A filing is listed only when Gemini and Claude, asked separately, both see a real event in it.</p>
        <When id="filings" />
        {f ? <p className="note">{f.sources.filings.status === "ok" ? "Up to date" : "Source error, showing last good data"}, checked {day(f.sources.filings.checked_at)}. {num(read)} filings read on {f.days.length} days. {f.highlights.length} listed.{f.judged.failed > 0 && ` ${num(f.judged.failed)} could not be judged and will be tried again.`}{f.judged.left > 0 && ` ${num(f.judged.left)} are still waiting to be judged.`}</p>
          : <p><b>Not running yet.</b> The first list appears after the first run.</p>}
      </section>
      {f && <FilingList highlights={f.highlights} topics={f.topics} />}
      {f && <section><h2>Keywords</h2>
        <ul className="plain">{f.topics.map((t) => <li key={t.id}><b>{t.name}:</b> {t.phrases.join(", ")}</li>)}</ul>
        <p><a href={FORM}>Add or remove keywords</a> (owner only). New keywords are also searched in the last 10 days.</p>
      </section>}
    </>
  );
}
