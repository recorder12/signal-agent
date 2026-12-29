import Link from "next/link";
import { notFound } from "next/navigation";
import { Fold } from "@/components/Fold";
import { Hot, Kind, Src } from "@/components/Mark";
import { Owner } from "@/components/Owner";
import { num } from "@/lib/format";
import { open } from "@/lib/memos";
import { dollars, shortDate, SIGNS, siteOf } from "@/lib/startup";
import { profileOf, profiles, raisedOf } from "@/lib/startups";

type Props = { params: Promise<{ id: string }> };
export const dynamicParams = false;
export const generateStaticParams = () => (profiles.length ? profiles.map((p) => ({ id: p.id })) : [{ id: "none" }]);
export async function generateMetadata({ params }: Props) { const p = profileOf((await params).id); return { title: p?.name ?? "Startup", description: p?.does }; }

const DAY = 86_400_000;

export default async function Page({ params }: Props) {
  const p = profileOf((await params).id);
  if (!p) notFound();
  const r = p.record, sum = raisedOf(p), memos = open.filter((m) => m.company === p.id), known = new Set(p.people.map((x) => x.name.split(" ").at(-1)!.toLowerCase()));
  const rest = p.officers.filter((o) => !known.has(o.name.split(" ").at(-1)!.toLowerCase()));
  const raises = [...(r?.raises ?? [])].reverse(), most = Math.max(1, ...raises.map((x) => x.sold));
  const last = p.events[0], fresh = (d: string) => d.length === 10 && Date.parse(p.looked) - Date.parse(d) < 45 * DAY;
  const parts = [["funding", "Funding", true], ["people", "People", true], ["vision", "Vision", p.vision.length], ["rivals", "Competitors", p.rivals.length], ["partners", "Works with", p.related.length], ["timeline", "Timeline", true]].filter((x) => x[2]) as [string, string, unknown][];
  return (
    <div className="firm-page">
      <section className="firm-head">
        <p className="back"><Link href="/memos">All followed companies</Link></p>
        <div className="firm-title"><h1>{p.name}</h1><span className="tags-row">{p.stage && <span className="tag solid">{p.stage.name}</span>}{r?.yc && <a className="tag k-partner" href={r.yc.url}>Y Combinator, {r.yc.batch}</a>}{p.followed && <span className="tag k-product">Followed weekly</span>}</span></div>
        <p className="does-line">{p.does}</p>
        <dl className="tiles">
          {sum > 0 && <div className="main"><dt>Raised in two years, told to the SEC</dt><dd>{dollars(sum)}</dd><small>{r!.raises.length} {r!.raises.length === 1 ? "filing" : "filings"}, last {shortDate(r!.raises[0].date)}</small></div>}
          <div><dt>Last named round</dt><dd>{p.stage?.name ?? "Not announced"}</dd>{p.stage && <small>{shortDate(p.stage.date)}</small>}</div>
          {r?.founded ? <div><dt>Incorporated</dt><dd>{r.founded}</dd></div> : null}
          {r?.yc?.team ? <div><dt>Team</dt><dd>{r.yc.team}</dd><small>people</small></div> : null}
          {r && (r.city || r.state) && <div><dt>Place</dt><dd>{r.city || r.state}</dd>{r.city && r.state && <small>{r.state}</small>}</div>}
          {p.website && <div><dt>Website</dt><dd><a href={p.website}>{siteOf(p.website)}</a></dd></div>}
        </dl>
        {(last || p.after_stage) && <ul className="key-points">
          {last && <li><Kind k={last.kind} /><span><b><Hot>{last.title}</Hot></b> <span className="soft">{shortDate(last.date)}</span>{fresh(last.date) && <span className="new">New</span>}</span></li>}
          {p.after_stage && <li><Kind k="raise" /><span><b>{dollars(p.after_stage.sold)}</b> told to the SEC after its {p.stage!.name} round. No page names this round.</span></li>}
        </ul>}
        {!p.same && <p className="alert">Nothing in public records proves that these pages speak about the same firm. Check it before you use this page.</p>}
      </section>
      <nav className="jump" aria-label="Parts of this page">{parts.map(([id, name]) => <a key={id} href={`#${id}`}>{name}</a>)}</nav>
      {memos.length > 0 && <section><h2>Memos</h2><ul className="reports">{memos.map((m) => <li key={m.id}><Link href={`/memo/${m.id}`}>Memo of {shortDate(m.written_at.slice(0, 10))}</Link></li>)}</ul></section>}
      <Owner company={{ id: p.id, name: p.name }} followed={Boolean(p.followed)} />
      <div className="firm-grid">
        <div>
          {(p.problem || p.customers) && <section className="panel">{p.problem && <><h2>Problem</h2><p className="big-text"><Hot>{p.problem.text}</Hot></p><Src p={p.problem} /></>}{p.customers && <><h2>Customers</h2><p className="big-text"><Hot>{p.customers.text}</Hot></p><Src p={p.customers} /></>}</section>}
          <section className="panel" id="people"><h2>People</h2>{p.people.length > 0 && <ul className="cards">{p.people.map((x) => <li key={x.name}><h3>{x.name}</h3><p className="role">{x.role}</p>{x.before && <p>{x.before}</p>}<p className="proof"><Src p={x} />{x.on_form && <span className="src seen">In its SEC form</span>}</p></li>)}</ul>}
            {rest.length > 0 && <><h3 className="sub-h">Also named in its SEC form</h3><ul className="names">{rest.map((o) => <li key={o.name}><b>{o.name}</b> <span className="soft">{o.roles.join(", ").toLowerCase()}</span></li>)}</ul></>}{!p.people.length && !rest.length && <p>No founder or officer was found with a source.</p>}</section>
          {p.vision.length > 0 && <section className="panel" id="vision"><h2>What they want to build</h2>{p.vision.map((x) => <div className="saying" key={x.says}><p className="big-text"><Hot>{x.says}</Hot></p><p className="proof"><b>{x.who}</b>{x.date && <span className="soft">{shortDate(x.date)}</span>}<Src p={x} /></p></div>)}</section>}
          <section className="panel" id="timeline"><div className="head"><h2>Timeline</h2><p className="note">Looked at last on {shortDate(p.looked)}</p></div>{p.events.length ? <ol className="events">{p.events.map((e) => <li key={e.url + e.title}><time dateTime={e.date}>{shortDate(e.date)}{fresh(e.date) && <span className="new">New</span>}</time><div><Kind k={e.kind} /><p><b><Hot>{e.title}</Hot></b></p><p className="proof"><Src p={e} />{(e.more?.length ?? 0) > 0 && <span className="soft">and {e.more!.length} more {e.more!.length === 1 ? "page" : "pages"}</span>}</p></div></li>)}</ol> : <p>No event was found.</p>}</section>
        </div>
        <div>
          <section className="panel" id="funding"><h2>Funding</h2>
            {p.rounds.length > 0 && <ul className="rounds">{p.rounds.map((x) => <li key={x.name + x.date}><div><b>{x.name}</b>{x.amount ? <strong>{dollars(x.amount)}</strong> : <span className="no">Amount not stated</span>}</div><p>{x.date && <span className="soft">{shortDate(x.date)}</span>} {x.lead ? <>Led by <b>{x.lead}</b></> : "Lead not named"}{x.investors.length > 0 && <>, with {x.investors.join(", ")}</>}</p><Src p={x} /></li>)}</ul>}
            {raises.length > 0 && <><h3 className="sub-h">Told the SEC</h3><ul className="sec-bars">{raises.map((x) => <li key={x.url}><a href={x.url}>{shortDate(x.date)}</a><span className="track"><i style={{ width: `${Math.max(2, (x.sold / most) * 100)}%` }} /></span><b>{dollars(x.sold)}</b></li>)}</ul><p className="note">Shares or debt sold, by Form D. The form names no round, and one round can stand in several forms.</p></>}
            {!p.rounds.length && !raises.length && <p>No raise was found.</p>}</section>
          {p.rivals.length > 0 && <section className="panel" id="rivals"><h2>Competitors</h2><ul className="pairs">{p.rivals.map((x) => <li key={x.name}><h3>{x.name}</h3><p><Hot>{x.why}</Hot></p><p className="proof"><Src p={x} />{x.inferred && <span className="soft">Compared by an AI, not by the page</span>}</p></li>)}</ul></section>}
          {p.related.length > 0 && <section className="panel" id="partners"><h2>Works with</h2><ul className="pairs">{p.related.map((x) => <li key={x.name + x.how}><h3>{x.name}</h3><p><Hot>{x.how}</Hot></p><p className="proof"><Src p={x} /></p></li>)}</ul></section>}
          {r && (r.grants || r.patents > 0 || r.topics.length > 0) && <section className="panel"><h2>In the layers and public records</h2><ul className="pairs">
            {r.grants && <li><h3>US research grants</h3><p>{num(r.grants.count)}, together <mark>{dollars(r.grants.usd)}</mark>. The last came from the {r.grants.agency} on {shortDate(r.grants.last)}: {r.grants.title}.</p><p className="proof"><Src p={{ url: "https://www.sbir.gov/portfolio", state: "seen" }} /></p></li>}
            {r.patents > 0 && <li><h3>Patents</h3><p><mark>{r.patents}</mark> US {r.patents === 1 ? "application" : "applications"} published under this name in the last weeks. Another firm may have the same name.</p></li>}
            {r.topics.map((x) => <li key={x.name}><h3>{x.name}</h3><p>Stands in its own description, and <Link href={x.page}>Layer {x.layer}</Link> sees it rising.</p></li>)}</ul></section>}
        </div>
      </div>
      {p.not_found.length > 0 && <Fold title="What was not found" side={`${p.not_found.length}`}><ul>{p.not_found.map((x) => <li key={x}>{x}</li>)}</ul></Fold>}
      <Fold title="How this page was checked"><p>{p.check.kept} of {p.check.rows} lines passed. For each one a program looked for the copied words on the page, and {p.check.second_model ? "Gemini compared claim and words" : "Gemini was not available for the second look"}. {p.check.closed > 0 && `${p.check.closed} lines come from pages that refused the program, and they are marked “not checked”.`}</p>
        {p.same && <p>The same firm: {p.same}</p>}{r && r.signs.length > 0 && <p>Why it was chosen: {r.signs.map((s) => SIGNS[s].toLowerCase()).join(", ")}.</p>}<p className="note">Written by Claude on {shortDate(p.at)}. Not advice to invest.</p></Fold>
    </div>);
}
