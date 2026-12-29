import Link from "next/link";
import { notFound } from "next/navigation";
import { Fold } from "@/components/Fold";
import { Owner } from "@/components/Owner";
import { num } from "@/lib/format";
import { open } from "@/lib/memos";
import { dollars, KINDS, shortDate, SIGNS, siteOf } from "@/lib/startup";
import { profileOf, profiles, raisedOf, type Proof } from "@/lib/startups";

type Props = { params: Promise<{ id: string }> };
export const dynamicParams = false;
export const generateStaticParams = () => (profiles.length ? profiles.map((p) => ({ id: p.id })) : [{ id: "none" }]);
export async function generateMetadata({ params }: Props) { const p = profileOf((await params).id); return { title: p?.name ?? "Startup", description: p?.does }; }

/** The address of the page that proves a line. A page that refused the program is marked, so nobody takes it for checked. */
function Src({ p }: { p: Proof }) { return <span className="src"><a href={p.url}>{siteOf(p.url)}</a>{p.state === "closed" && <span title="The program could not open this page, so its words were not checked."> not checked</span>}</span>; }

export default async function Page({ params }: Props) {
  const p = profileOf((await params).id);
  if (!p) notFound();
  const r = p.record, sum = raisedOf(p), memos = open.filter((m) => m.company === p.id), known = new Set(p.people.map((x) => x.name.split(" ").at(-1)!.toLowerCase()));
  const rest = p.officers.filter((o) => !known.has(o.name.split(" ").at(-1)!.toLowerCase()));
  return (
    <>
      <section className="lead"><p><Link href="/memos">All followed companies</Link></p><h1>{p.name}</h1><p>{p.does}</p>
        <dl className="facts-row">
          <div><dt>Last named round</dt><dd>{p.stage ? <>{p.stage.name}<small>{shortDate(p.stage.date)}</small></> : <>Not announced</>}</dd></div>
          {sum > 0 && <div><dt>Told the SEC in two years</dt><dd>{dollars(sum)}<small>{r!.raises.length} {r!.raises.length === 1 ? "filing" : "filings"}</small></dd></div>}
          {r?.founded ? <div><dt>Incorporated</dt><dd>{r.founded}</dd></div> : null}
          {r && (r.city || r.state) && <div><dt>Place</dt><dd>{[r.city, r.state].filter(Boolean).join(", ")}</dd></div>}
          {r?.yc && <div><dt>Y Combinator</dt><dd><a href={r.yc.url}>{r.yc.batch}</a>{r.yc.team ? <small>{r.yc.team} people</small> : null}</dd></div>}
          {p.website && <div><dt>Site</dt><dd><a href={p.website}>{siteOf(p.website)}</a></dd></div>}
        </dl>
        {p.after_stage && <p>After that round it told the SEC of {dollars(p.after_stage.sold)} more. No page names this round.</p>}
        {!p.same && <p className="down">Nothing in public records proves that these pages speak about the same firm. Check it before you use this page.</p>}
      </section>
      {memos.length > 0 && <section><h2>Memos</h2><ul className="reports">{memos.map((m) => <li key={m.id}><Link href={`/memo/${m.id}`}>Memo of {shortDate(m.written_at.slice(0, 10))}</Link></li>)}</ul></section>}
      <Owner company={{ id: p.id, name: p.name }} followed={Boolean(p.followed)} />
      {(p.problem || p.customers) && <section className="two-plain">{p.problem && <div><h2>Problem</h2><p>{p.problem.text} <Src p={p.problem} /></p></div>}{p.customers && <div><h2>Customers</h2><p>{p.customers.text} <Src p={p.customers} /></p></div>}</section>}
      <section><h2>Funding</h2>
        {p.rounds.length > 0 && <div className="scroll"><table className="left"><thead><tr><th>Round</th><th>Date</th><th>Amount</th><th>Lead</th><th>Others</th><th>Source</th></tr></thead><tbody>{p.rounds.map((x) => <tr key={x.name + x.date}><td><b>{x.name}</b></td><td>{x.date ? shortDate(x.date) : "–"}</td><td>{x.amount ? dollars(x.amount) : "Not stated"}</td><td>{x.lead || "Not named"}</td><td>{x.investors.join(", ") || "–"}</td><td><Src p={x} /></td></tr>)}</tbody></table></div>}
        {r && r.raises.length > 0 && <><h3>Told the SEC</h3><ul className="timeline">{r.raises.map((x) => <li key={x.url}><time dateTime={x.date}>{shortDate(x.date)}</time><b>{dollars(x.sold)}</b><div>of shares or debt sold. <a href={x.url}>Form D</a></div></li>)}</ul><p className="note">A Form D names no round. One round can stand in several forms.</p></>}
        {!p.rounds.length && !r?.raises.length && <p>No raise was found.</p>}
      </section>
      <section><h2>People</h2>{p.people.length > 0 && <ul className="people">{p.people.map((x) => <li key={x.name}><b>{x.name}</b><span>{x.role}</span><p>{x.before} <Src p={x} />{x.on_form && <span className="soft"> Also named in its SEC form.</span>}</p></li>)}</ul>}
        {rest.length > 0 && <p className="note">Also named in its SEC form: {rest.map((o) => `${o.name} (${o.roles.join(", ").toLowerCase()})`).join("; ")}.</p>}{!p.people.length && !rest.length && <p>No founder or officer was found with a source.</p>}</section>
      {p.vision.length > 0 && <section><h2>What they want to build</h2><ul className="people">{p.vision.map((x) => <li key={x.says}><b>{x.who}</b><span>{x.date && shortDate(x.date)}</span><p>{x.says} <Src p={x} /></p></li>)}</ul></section>}
      {(p.rivals.length > 0 || p.related.length > 0) && <section className="two-plain">
        {p.rivals.length > 0 && <div><h2>Competitors</h2><ul className="plain">{p.rivals.map((x) => <li key={x.name}><b>{x.name}</b> {x.why} <Src p={x} />{x.inferred && <span className="soft"> Compared by an AI, not by the page.</span>}</li>)}</ul></div>}
        {p.related.length > 0 && <div><h2>Works with</h2><ul className="plain">{p.related.map((x) => <li key={x.name}><b>{x.name}</b> {x.how} <Src p={x} /></li>)}</ul></div>}</section>}
      <section><div className="head"><h2>Timeline</h2><p className="note">Looked at last on {shortDate(p.looked)}</p></div>{p.events.length ? <ul className="timeline">{p.events.map((e) => <li key={e.url + e.title}><time dateTime={e.date}>{shortDate(e.date)}</time><span className="soft">{KINDS[e.kind]}</span><div>{e.title}. <Src p={e} />{(e.more?.length ?? 0) > 0 && <span className="soft"> and {e.more!.length} more {e.more!.length === 1 ? "page" : "pages"}</span>}</div></li>)}</ul> : <p>No event was found.</p>}</section>
      {r && (r.grants || r.patents > 0 || r.topics.length > 0) && <section><h2>In the layers and public records</h2><ul className="plain">
        {r.grants && <li><b>US research grants</b> {num(r.grants.count)}, together {dollars(r.grants.usd)}. The last came from the {r.grants.agency} on {shortDate(r.grants.last)}: {r.grants.title}. <a href="https://www.sbir.gov/portfolio">sbir.gov</a></li>}
        {r.patents > 0 && <li><b>Patents</b> {r.patents} US {r.patents === 1 ? "application" : "applications"} published under this name in the last weeks. Another firm may have the same name.</li>}
        {r.topics.map((t) => <li key={t.name}><b>{t.name}</b> stands in its own description, and <Link href={t.page}>Layer {t.layer}</Link> sees it rising.</li>)}</ul></section>}
      {p.not_found.length > 0 && <Fold title="What was not found" side={`${p.not_found.length}`}><ul>{p.not_found.map((x) => <li key={x}>{x}</li>)}</ul></Fold>}
      <Fold title="How this page was checked"><p>{p.check.kept} of {p.check.rows} lines passed. For each one a program looked for the copied words on the page, and {p.check.second_model ? "Gemini compared claim and words" : "Gemini was not available for the second look"}. {p.check.closed > 0 && `${p.check.closed} pages refused the program, and those lines are marked “not checked”.`}</p>
        {p.same && <p>The same firm: {p.same}</p>}{r && r.signs.length > 0 && <p>Why it was chosen: {r.signs.map((s) => SIGNS[s].toLowerCase()).join(", ")}.</p>}<p className="note">Written by Claude on {shortDate(p.at)}. Not advice to invest.</p></Fold>
    </>);
}
