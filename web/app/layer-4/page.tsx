import Link from "next/link";
import { When } from "@/components/Guide";
import { Line } from "@/components/Trends";
import { Warning } from "@/components/Warning";
import { pct } from "@/lib/format";
import { day } from "@/lib/layer3";
import { shortage, type Bottleneck, type Numbers, type Way } from "@/lib/shortage";

export const metadata = { title: "Bottlenecks" };

const WAY: Record<Way, string> = { worse: "Getting worse", steady: "No clear change", easing: "Easing", mixed: "Signs disagree" };
const PLACE = { numbers: "official numbers", companies: "company filings", news: "news and reports" };
const SOURCE: Record<string, string> = { prices: "Producer prices", orders: "Unfilled orders", factories: "Factory use", companies: "Company filings", news: "News" };
const month = (m: string) => new Date(`${m}-15T12:00:00Z`).toLocaleString("en-US", { month: "long", year: "numeric", timeZone: "UTC" });
const said = (n: Numbers) => n.kind === "price" ? `price ${pct(n.year)} in a year` : n.kind === "orders" ? `${n.months} months of orders waiting, ${pct(n.year)} in a year` : `factories ${n.full}% full, ${n.year} points more in a year`;

function Row({ b }: { b: Bottleneck }) {
  return (
    <li>
      <div className="head"><h3>{b.name}</h3><span className="score"><b>{b.places.length}</b> of 3 places</span></div>
      <p>{b.plain && `${b.plain.replace(/\.$/, "")}. `}<b>{WAY[b.way]}.</b> Seen in {b.places.map((p) => PLACE[p]).join(b.places.length > 2 ? ", " : " and ")}.{b.voices && b.voices.worse + b.voices.easing > 0 && ` Of ${b.voices.worse + b.voices.steady + b.voices.easing} pieces of evidence, ${b.voices.worse} say worse and ${b.voices.easing} say easing.`}</p>
      {b.note?.why && <p>{b.note.why} {b.note.source && <a href={b.note.source.url}>{b.note.source.title}</a>}</p>}
      {b.numbers.length > 0 && <ul className="plainlist">{b.numbers.slice(0, 3).map((n) => <li key={n.series}><Line values={n.line} /> {n.name}: {said(n)}</li>)}</ul>}
      {b.said_by + b.news.length > 0 && <details><summary>Evidence: {b.said_by} {b.said_by === 1 ? "company" : "companies"}, {b.news.length} {b.news.length === 1 ? "report" : "reports"}</summary>
        {b.companies.length > 0 && <ul>{b.companies.slice(0, 8).map((c) => <li key={c.url}><a href={c.url}>{c.company}{c.ticker && ` (${c.ticker})`}</a>, {c.form}, {c.date}, {c.side === "seller" ? "cannot make enough" : "cannot get enough"}: “{c.quote}”</li>)}</ul>}
        {b.news.length > 0 && <ul>{b.news.map((n) => <li key={n.url}><a href={n.url}>{n.title}</a>, {n.date}: {n.says}</li>)}</ul>}
      </details>}
      {b.note && b.note.suppliers.length > 0 && <p>Listed companies that make it: {b.note.suppliers.map((s, i) => <span key={s.company}>{i > 0 && ", "}<a href={s.source.url} title={s.does}>{s.company} ({s.ticker})</a></span>)}</p>}
      {b.solvers.length > 0 && <p>Could ease it, from Layer 1: {b.solvers.map((s, i) => <span key={s.name}>{i > 0 && "; "}<Link href={s.href}>{s.name}</Link> ({s.kind}): {s.how.replace(/\.$/, "")}</span>)}</p>}
      {b.note && b.note.next.length > 0 && <div className="guess"><p><b>May run short next, estimated by AI</b></p><ul>{b.note.next.map((n) => <li key={n.item}>{n.item}: {n.because} <a href={n.source.url}>{n.source.title}</a></li>)}</ul></div>}
    </li>
  );
}

export default function Page() {
  const s = shortage, rows = s?.bottlenecks ?? [];
  const many = rows.filter((b) => b.places.length > 1), one = rows.filter((b) => b.places.length === 1);
  const bad = s ? Object.entries(s.sources).filter(([, x]) => x.status !== "ok").map(([k]) => SOURCE[k] ?? k) : [];
  const n = s?.numbers;
  return (
    <>
      <Warning agents={["Layer 4"]} />
      <section className="lead">
        <h1>Bottlenecks</h1>
        <p>What is running short, and what may run short next. Three places are read apart from each other: official numbers, what companies tell the SEC, and news and expert reports. Each counts the same.</p>
        <When id="shortages" />
        {!s ? <p><b>Not running yet.</b> The first list appears after the first run.</p>
          : <p className="note">Checked {day(s.run_at)}.{n?.prices && ` Prices of ${n.prices.followed} products through ${month(n.prices.month)}.`}{n?.orders && ` Orders and factories of ${n.orders.followed + (n.factories?.followed ?? 0)} industries.`} {s.filings.found} filings of the last {s.filings.days} days with words such as “supply constraints”.{s.filings.left > 0 && ` ${s.filings.left} are still to be read.`}{bad.length > 0 && ` Could not be read: ${bad.join(", ")}. The last good data is shown.`} {s.note}</p>}
      </section>
      {s && <>
        <section><h2>Seen in more than one place</h2>{many.length ? <ul className="topics">{many.map((b) => <Row key={b.name} b={b} />)}</ul> : <p>None now.</p>}</section>
        <section><h2>Seen in one place</h2><p>Weaker evidence. A price alone can rise because of costs, tariffs or weather, and not because something is short.</p>{one.length ? <ul className="topics">{one.map((b) => <Row key={b.name} b={b} />)}</ul> : <p>None now.</p>}</section>
        <section><h2>Prices that have just begun to rise</h2>
          <p>A possible first sign. The last three months rose more than in almost any three months of the past ten years.</p>
          {s.starting.length ? <div className="scroll"><table><thead><tr><th>Product</th><th>Three months</th><th>One year</th><th>Three years</th></tr></thead><tbody>{s.starting.map((x) => <tr key={x.series}><td>{x.name}</td><td>{pct(x.quarter ?? 0)}</td><td>{pct(x.year)}</td><td><Line values={x.line} /></td></tr>)}</tbody></table></div> : <p>None now.</p>}
        </section>
        <section><h2>How a row gets here</h2><ul>
          <li><b>Official numbers:</b> a price at least 10% higher than a year ago, 5 points more than all products, and a bigger rise than in 95% of the past ten years. Or more unfilled orders, or fuller factories, than in 95% of that time.</li>
          <li><b>Company filings:</b> at least two companies say that they cannot get or make enough of it now. Two AI models read each passage apart from each other, and both must agree. Warnings about what could happen do not count.</li>
          <li><b>News and reports:</b> at least two different publishers in the last weeks.</li>
        </ul><p className="note">Sources: US Bureau of Labor Statistics, US Census Bureau, Federal Reserve, SEC, and the linked pages. The lists of companies show who makes a product. They are not advice to invest.</p></section>
      </>}
    </>
  );
}
