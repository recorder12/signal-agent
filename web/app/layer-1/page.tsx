import { Planned } from "@/components/Planned";
import { layer1, type Checked, type Move } from "@/lib/layer1";
import { day, num, pct } from "@/lib/layer3";

export const metadata = { title: "Technology" };

const LABEL = { ok: "Up to date", pending: "Waiting for first run", source_error: "Source error, showing last good data" } as const;
const WHO = { primary: "Gemini", second: "Claude", judge: "Third opinion" } as const;

function change(m?: Move) {
  if (!m) return "–";
  return m.change_pct == null ? (m.now ? "New" : "–") : pct(m.change_pct);
}

function Theme({ name, r }: { name: string; r: Checked }) {
  const v = r.final;
  const answer = v ? (v.is_signal ? `${r.level} signal, ${v.stage}` : "Not a real change") : r.tag === "Disputed" ? "The models disagree" : r.tag === "No verified quote" ? "Not shown as a signal" : "Not judged";
  const source = v?.quote_verified ? r.evidence.find((e) => e.kind !== "count" && e.text.toLowerCase().includes(v.quote.toLowerCase())) : undefined;
  return (
    <article className="theme">
      <h3>{name}</h3>
      <p className="verdict"><b>{answer}</b> · {r.tag}</p>
      {v && <p>{v.reason}</p>}
      {v?.is_signal && source && <blockquote>{v.quote} <a href={source.url}>{source.title}</a></blockquote>}
      <ul className="counts">{r.evidence.filter((e) => e.kind === "count").map((e) => <li key={e.text}>{e.text}</li>)}</ul>
      <details><summary>What each model said, and the evidence</summary>
        <ul className="plain">
          {(["primary", "second", "judge"] as const).map((k) => r.opinions[k] && (
            <li key={k}><b>{WHO[k]}:</b> {r.opinions[k]!.is_signal ? `real change, ${r.opinions[k]!.stage}` : "not a real change"}. {r.opinions[k]!.reason}</li>
          ))}
          {r.note && <li>{r.note}</li>}
          {r.evidence.filter((e) => e.kind !== "count").map((e) => <li key={e.url}>{e.kind === "paper" ? "Paper" : "Filing"}: <a href={e.url}>{e.title}</a></li>)}
        </ul>
      </details>
    </article>
  );
}

export default function Page() {
  if (!layer1) return <Planned n={1} />;
  const { papers, filings, checked, discovery, sources, themes } = layer1;
  const name = Object.fromEntries(themes.map((t) => [t.id, t.name]));
  const rank = (r: Checked) => (r.final?.is_signal ? 0 : r.tag === "Disputed" ? 1 : 2);
  const moved = Object.entries(checked).sort((a, b) => rank(a[1]) - rank(b[1]));
  const domains = [...new Set(themes.map((t) => t.domain))];
  return (
    <>
      <section className="lead">
        <h1>Technology</h1>
        <p>{themes.length} themes, counted every day in research papers and company filings. When a theme moves more than chance would explain, Gemini and Claude judge it separately.</p>
        <ul className="sources">
          <li><b>arXiv papers</b> {LABEL[sources.papers.status]} · checked {day(sources.papers.checked_at)}</li>
          <li><b>SEC filings</b> {LABEL[sources.filings.status]} · checked {day(sources.filings.checked_at)}</li>
        </ul>
      </section>
      <section>
        <h2>Themes that moved</h2>
        {moved.length ? <div className="themes">{moved.map(([id, r]) => <Theme key={id} name={name[id] ?? id} r={r} />)}</div>
          : <p>No theme moved enough to be judged in the last run.</p>}
        <p className="note">A signal is Confirmed only when three kinds of source show it. This layer reads two so far, so Emerging is the highest level it can give.</p>
      </section>
      <section>
        <h2>Every theme, last 28 days</h2>
        <div className="scroll"><table>
          <thead><tr><th>Theme</th><th>Papers</th><th>Change</th><th>Filings</th><th>Change</th></tr></thead>
          {domains.map((d) => (
            <tbody key={d}><tr className="sum"><td colSpan={5}>{d}</td></tr>
              {themes.filter((t) => t.domain === d).map((t) => {
                const p = papers?.themes[t.id], f = filings?.themes[t.id];
                return <tr key={t.id}><td>{t.name}</td><td>{p ? num(p.now) : "–"}</td><td>{change(p)}</td><td>{f ? num(f.now) : "–"}</td><td>{change(f)}</td></tr>;
              })}</tbody>
          ))}
        </table></div>
        <p className="note">Papers are compared with the 84 days before, corrected for how many papers arXiv received in total. Filings are compared with the same days last year. Forms 10-K, 10-Q, 8-K and S-1.</p>
      </section>
      {discovery && (
        <section>
          <h2>Rising phrases not tracked yet</h2>
          <p>Found by code in {num(discovery.papers)} papers, {discovery.from} to {discovery.to}. A phrase becomes a theme only after a person approves it.</p>
          {discovery.phrases.length ? <div className="scroll"><table><thead><tr><th>Phrase</th><th>Papers this week</th><th>Usual</th><th>Example</th></tr></thead>
            <tbody>{discovery.phrases.map((p) => <tr key={p.phrase}><td>{p.phrase}</td><td>{p.papers}</td><td>{p.usual}</td><td><a href={p.example.url}>{p.example.title}</a></td></tr>)}</tbody></table></div>
            : <p>None this week.</p>}
        </section>
      )}
    </>
  );
}
