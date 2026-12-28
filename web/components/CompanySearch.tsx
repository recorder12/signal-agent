"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import { Cells } from "@/components/Layers";
import type { Company } from "@/lib/companies";
import { about, matches, near, textOf, wordsOf } from "@/lib/find";
import { LAYERS } from "@/lib/layers";

const STEP = 40;

/** The words come from the search box in the header. */
export function CompanySearch({ companies }: { companies: Company[] }) {
  const text = useSearchParams().get("q") ?? "";
  const [layers, setLayers] = useState<number[]>([]);
  const [kind, setKind] = useState("all");
  const [shown, setShown] = useState(STEP);
  const rows = useMemo(() => {
    const words = wordsOf(text);
    return companies
      .filter((c) => (kind === "all" || c.listed === (kind === "listed")) && (!layers.length || layers.some((l) => c.layers.includes(l))) && matches(textOf(c), words))
      .map((c, i) => ({ c, i, near: near(c, text), hits: layers.filter((l) => c.layers.includes(l)).length }))
      // The named company first, then companies in more of the chosen layers. The rest keeps the order of the agent.
      .sort((a, b) => b.near - a.near || b.hits - a.hits || a.i - b.i)
      .map(({ c }) => c);
  }, [companies, text, layers, kind]);
  const change = (f: () => void) => { f(); setShown(STEP); };
  return (
    <section>
      <div className="filters">
        <div className="periods" role="group" aria-label="Layers">{LAYERS.map((l) => <button key={l.n} type="button" aria-pressed={layers.includes(l.n)} onClick={() => change(() => setLayers((x) => (x.includes(l.n) ? x.filter((y) => y !== l.n) : [...x, l.n])))}>{l.n} {l.name}</button>)}</div>
        <div className="periods" role="group" aria-label="Kind of company">{[["all", "All"], ["listed", "Listed on an exchange"], ["other", "No listing found"]].map(([k, n]) => <button key={k} type="button" aria-pressed={kind === k} onClick={() => change(() => setKind(k))}>{n}</button>)}</div>
      </div>
      <p className="count" aria-live="polite"><b>{rows.length}</b> {rows.length === 1 ? "company" : "companies"}{text && ` for “${text}”`}</p>
      {rows.length > 0 && <div className="items">
        <p className="cols firm" aria-hidden="true"><span>Company</span><span>Ticker</span><span>What it does</span><span>Signals</span><span>Layers</span></p>
        {rows.slice(0, shown).map((c) => (
          <details key={c.id} className="line-item firm" open={rows.length === 1 || undefined}>
            <summary><b>{c.name}</b><span className="ticker">{c.ticker || "–"}</span><span className={c.does ? "does" : "does soft"}>{about(c)}</span><span data-label="Signals">{c.signals.length}</span><Cells on={c.layers} /></summary>
            <div className="inside">
              {c.does && <p>{c.does}</p>}
              {c.listing && <p>Listed on the {c.exchange} as {c.ticker.replace(/\.[A-Z]+$/, "")}. <a href={c.listing}>Source</a></p>}
              <table className="signals"><tbody>{c.signals.map((s) => <tr key={s.kind + s.text}><td>{s.date}</td><td><Link href={s.page}>{s.layer} {s.kind}</Link></td><td>{s.text}{s.url && <> <a href={s.url}>Source</a></>}</td></tr>)}</tbody></table>
              <p className="note">{c.review === "approved" ? "Reviewed by the owner." : "Not reviewed yet."}{c.layers.length > 1 && c.apart === 1 && " Its layers come from one SEC form."}</p>
            </div>
          </details>))}
      </div>}
      {rows.length > shown && <button type="button" className="more" onClick={() => setShown(shown + STEP)}>Show more</button>}
      {!rows.length && <p>No company fits. Try another word in the search box, or fewer layers.</p>}
    </section>
  );
}
