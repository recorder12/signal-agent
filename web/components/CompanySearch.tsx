"use client";
import Link from "@/components/Link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { Cells } from "@/components/Layers";
import type { Company } from "@/lib/companies";
import { about, matches, near, textOf, without, wordsIn, wordsOf } from "@/lib/find";
import { LAYERS } from "@/lib/layers";
import { dollars, secForm, shortDate, SIGNS, siteOf, type Startup } from "@/lib/startup";

const STEP = 40;
type Row = { s: Startup; c?: undefined } | { c: Company; s?: undefined };
const KIND = [["startup", "Startups"], ["listed", "Listed on an exchange"], ["other", "Other private firms"], ["all", "All"]] as const;
const FILTER = ["new", "again", "yc", "grant", "patent", "topic"];

/** The words come from the search box in the header. Startups come first. */
export function CompanySearch({ companies }: { companies: Company[] }) {
  const text = useSearchParams().get("q") ?? "";
  const [startups, setStartups] = useState<Startup[] | null>(null);
  const [layers, setLayers] = useState<number[]>([]);
  const [signs, setSigns] = useState<string[]>([]);
  const [chosen, setKind] = useState<string | null>(null);
  const [shown, setShown] = useState(STEP);
  useEffect(() => { fetch("/startups.json").then((r) => r.json()).then(setStartups).catch(() => setStartups([])); }, []);
  // Somebody who types a name wants that company, whatever kind it is.
  const kind = chosen ?? (text || layers.length ? "all" : "startup");
  const rows = useMemo(() => {
    const words = wordsOf(text), list = startups ?? [];
    const all: { row: Row; all: string; layers: number[]; near: number }[] = [
      ...(kind === "startup" || kind === "all" ? list.map((s) => ({ row: { s } as Row, all: wordsIn(s), layers: s.layers ?? [], near: near({ name: s.name, ticker: "" }, text) })) : []),
      ...(kind === "startup" || signs.length ? [] : without(companies, list).filter((c) => kind === "all" || c.listed === (kind === "listed")).map((c) => ({ row: { c } as Row, all: textOf(c), layers: c.layers, near: near(c, text) }))),
    ];
    return all.filter((x) => matches(x.all, words) && (!layers.length || layers.some((l) => x.layers.includes(l))) && signs.every((k) => x.row.s?.signs?.includes(k)))
      .map((x, i) => ({ ...x, i, hits: layers.filter((l) => x.layers.includes(l)).length }))
      // The named company first, then companies in more of the chosen layers. The rest keeps the order of the agent.
      .sort((a, b) => b.near - a.near || b.hits - a.hits || a.i - b.i).map((x) => x.row);
  }, [companies, startups, text, layers, signs, kind]);
  const change = (f: () => void) => { f(); setShown(STEP); };
  const flip = <T,>(x: T[], v: T) => (x.includes(v) ? x.filter((y) => y !== v) : [...x, v]);
  return (
    <section>
      <div className="filters">
        <div className="periods" role="group" aria-label="Kind of company">{KIND.map(([k, n]) => <button key={k} type="button" aria-pressed={kind === k} onClick={() => change(() => setKind(k))}>{n}</button>)}</div>
        <div className="periods" role="group" aria-label="Layers">{LAYERS.map((l) => <button key={l.n} type="button" aria-pressed={layers.includes(l.n)} onClick={() => change(() => setLayers((x) => flip(x, l.n)))}>{l.n} {l.name}</button>)}</div>
        {(kind === "startup" || kind === "all") && <div className="periods" role="group" aria-label="Signs of a startup">{FILTER.map((k) => <button key={k} type="button" aria-pressed={signs.includes(k)} onClick={() => change(() => setSigns((x) => flip(x, k)))}>{SIGNS[k]}</button>)}</div>}
      </div>
      <p className="count" aria-live="polite">{startups ? <><b>{rows.length.toLocaleString("en-US")}</b> {rows.length === 1 ? "company" : "companies"}{text && ` for “${text}”`}</> : "Loading the startups."}</p>
      {rows.length > 0 && <div className="items">
        <p className="cols firm" aria-hidden="true"><span>Company</span><span>Status</span><span>What it does</span><span>Raised, 2 years</span><span>Signs</span><span>Layers</span></p>
        {rows.slice(0, shown).map((r) => (r.s ? <StartupRow key={r.s.id} s={r.s} open={rows.length === 1} /> : <CompanyRow key={r.c.id} c={r.c} open={rows.length === 1} />))}
      </div>}
      {rows.length > shown && <button type="button" className="more" onClick={() => setShown(shown + STEP)}>Show more</button>}
      {startups && !rows.length && <p>No company fits. Try another word in the search box, or fewer filters.</p>}
    </section>
  );
}

function StartupRow({ s, open }: { s: Startup; open: boolean }) {
  return (
    <details className="line-item firm" open={open || undefined}>
      <summary><b>{s.name}</b><span className="ticker">{s.stage ? <span className="tag solid">{s.stage}</span> : "Private"}</span><span className={s.does ? "does" : "does soft"}>{s.does ?? s.place}</span><span data-label="Raised" className="money">{s.raised ? dollars(s.raised) : "–"}</span><span data-label="Signs">{s.signs?.length ?? 0}</span><Cells on={s.layers ?? []} /></summary>
      <div className="inside">
        {s.does && <p className="big-text">{s.does}</p>}
        {s.signs && <p className="tags-row">{s.signs.map((k) => <span key={k} className="tag k-product">{SIGNS[k]}</span>)}</p>}
        {s.page ? <p><Link className="more main open-page" href={`/memos/${s.id}`}>Open the page of {s.name}</Link></p> : <p className="soft">Not researched yet. {s.does ? "" : "Public records do not say what it makes."}</p>}
        <p>{[s.place, s.founded && `incorporated in ${s.founded}`].filter(Boolean).join(", ")}{s.site && <> <a href={s.site.startsWith("http") ? s.site : `https://${s.site}`}>{siteOf(s.site)}</a></>}</p>
        <table className="signals"><tbody>
          {s.raises?.map(([day, sold, id]) => <tr key={id}><td>{day}</td><td>Raise</td><td>Told the SEC it sold {dollars(sold)} of shares or debt. <a href={secForm(s.cik!, id)}>Form D</a></td></tr>)}
          {s.batch && <tr><td></td><td>Y Combinator</td><td>Batch {s.batch}. <a href={s.yc}>Directory</a></td></tr>}
          {s.grants && <tr><td>{s.grants.last}</td><td>US grant</td><td>{s.grants.count} {s.grants.count === 1 ? "award" : "awards"}, together {dollars(s.grants.usd)}, the last from the {s.grants.agency}.</td></tr>}
          {s.patents && <tr><td></td><td>Patents</td><td>{s.patents} {s.patents === 1 ? "application" : "applications"} published under this name in the last weeks.</td></tr>}
          {s.topics?.map((t) => <tr key={t.name}><td></td><td>Rising topic</td><td>Its own description names {t.name}. <Link href={t.page}>Layer {t.layer}</Link></td></tr>)}
        </tbody></table>
      </div>
    </details>);
}

function CompanyRow({ c, open }: { c: Company; open: boolean }) {
  return (
    <details className="line-item firm" open={open || undefined}>
      <summary><b>{c.name}</b><span className="ticker">{c.ticker || "Private"}</span><span className={c.does ? "does" : "does soft"}>{about(c)}</span><span data-label="Raised">–</span><span data-label="Signs">{c.signals.length}</span><Cells on={c.layers} /></summary>
      <div className="inside">
        {c.does && <p className="big-text">{c.does}</p>}
        {c.listing && <p>Listed on the {c.exchange} as {c.ticker.replace(/\.[A-Z]+$/, "")}. <a href={c.listing}>Source</a></p>}
        {!c.listed && <p className="soft">No listing found.</p>}
        <table className="signals"><tbody>{c.signals.map((s) => <tr key={s.kind + s.text}><td>{s.date}</td><td><Link href={s.page}>{s.layer} {s.kind}</Link></td><td>{s.text}{s.url && <> <a href={s.url}>Source</a></>}</td></tr>)}</tbody></table>
        <p className="note">{c.review === "approved" ? "Reviewed by the owner." : "Not reviewed yet."}{c.layers.length > 1 && c.apart === 1 && " Its layers come from one SEC form."}</p>
      </div>
    </details>);
}
