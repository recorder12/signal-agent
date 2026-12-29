import Link from "next/link";
import { Fold } from "@/components/Fold";
import { Hot, Kind } from "@/components/Mark";
import { Owner } from "@/components/Owner";
import { Warning } from "@/components/Warning";
import { num } from "@/lib/format";
import { day } from "@/lib/layer3";
import { open } from "@/lib/memos";
import { dollars, shortDate } from "@/lib/startup";
import { newest, profiles, raisedOf, startups, type Profile } from "@/lib/startups";

export const metadata = { title: "Investment memos" };
const STANCE = { invest: "Invest", watch: "Watch", pass: "Pass" };

/** The last round that a page names, or how much the SEC was told. */
export function Stage({ p }: { p: Profile }) { return p.stage ? <><span className="tag solid">{p.stage.name}</span><small>{shortDate(p.stage.date)}</small></> : <span className="soft">Not announced</span>; }

function Table({ rows }: { rows: Profile[] }) {
  return (
    <div className="scroll"><table className="firms-table"><thead><tr><th>Company</th><th>What it does</th><th>Last named round</th><th>Told the SEC</th><th>Newest event</th></tr></thead><tbody>
      {rows.map((p) => { const e = p.events[0], sum = raisedOf(p); return (
        <tr key={p.id}><td><Link href={`/memos/${p.id}`}><b>{p.name}</b></Link></td><td>{p.does}</td><td><Stage p={p} /></td><td className="money">{sum ? dollars(sum) : "–"}</td><td>{e ? <><Kind k={e.kind} /> <Hot>{e.title}</Hot><small>{shortDate(e.date)}</small></> : "–"}</td></tr>); })}
    </tbody></table></div>);
}

export default function Page() {
  const mine = profiles.filter((p) => p.followed).sort((a, b) => (b.events[0]?.date ?? "").localeCompare(a.events[0]?.date ?? "")), rest = profiles.filter((p) => !p.followed), news = newest(8);
  return (
    <>
      <Warning agents={["Startups"]} />
      <section className="lead"><h1>Investment memos</h1>
        <p>Young private companies, each with its own page: rounds, founders, vision, rivals and news, with the source of every line. On request, Claude Opus and Gemini Neon argue about one of them and write a memo.</p>
        {startups && <p className="note">Updated {day(startups.run_at)}. {mine.length} of {startups.slots} places are followed every week, chosen from <Link href="/search">{num(startups.count.companies)} startups</Link>. A list to look into, not advice to invest.</p>}
      </section>
      {open.length > 0 && <section><h2>Memos</h2><ul className="reports">{open.map((m) => <li key={m.id}><Link href={`/memo/${m.id}`}>{m.name}</Link><span>{shortDate(m.written_at.slice(0, 10))} {m.partners.map((p) => <span key={p.who}>{p.who}: <b className={`tag s-${p.final.stance}`}>{STANCE[p.final.stance]}</b></span>)}</span></li>)}</ul></section>}
      <Owner names={profiles.map((p) => ({ id: p.id, name: p.name }))} />
      {news.length > 0 && <section><h2>What is new</h2><ul className="timeline">{news.map((e) => <li key={e.id + e.title}><time dateTime={e.date}>{shortDate(e.date)}</time><Kind k={e.kind} /><div><Link href={`/memos/${e.id}`}><b>{e.name}</b></Link> <Hot>{e.title}</Hot>. <a href={e.url}>Source</a>{(e.more?.length ?? 0) > 0 && <span className="soft"> and {e.more!.length} more</span>}</div></li>)}</ul></section>}
      <section><div className="head"><h2>Followed every week</h2><p className="note">Newest event first</p></div>{mine.length ? <Table rows={mine} /> : <p>The first companies are being researched.</p>}</section>
      {rest.length > 0 && <Fold title="Researched, but not followed" side={`${rest.length}`}><Table rows={rest} /></Fold>}
      <Fold title="How a company gets here"><p>Code joins three public lists: raises told to the SEC, the Y Combinator directory, and US research grants. It keeps companies that are at most six years old and raised $0.5 to $40 million in two years. Then it counts signs, such as a new raise, a grant, a patent application, or a topic that Layers 1 to 4 see rising. The order comes from these counts. No model ranks a company.</p>
        <p>Claude researches the first ones and must copy the words that prove each line. A program opens the page and looks for these words, and Gemini compares claim and words. A line that fails is left out. A page is shown only if something besides the name proves that it is the same company.</p>
        <p className="note">Seed to Series A only. A company leaves when it is bought, closes, or grows out of this range. The owner can add and remove companies.</p></Fold>
    </>);
}
