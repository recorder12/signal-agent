"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import type { Company } from "@/lib/companies";

const LAYER: Record<number, string> = { 1: "Technology", 2: "Spread", 3: "Formation", 4: "Bottlenecks" };
const STEP = 30;

export function CompanySearch({ companies }: { companies: Company[] }) {
  const [text, setText] = useState("");
  const [layers, setLayers] = useState<number[]>([]);
  const [kind, setKind] = useState("all");
  const [shown, setShown] = useState(STEP);
  const rows = useMemo(() => {
    const words = text.toLowerCase().split(/\s+/).filter(Boolean);
    return companies
      .filter((c) => (kind === "all" || c.listed === (kind === "listed")) && (!layers.length || layers.some((l) => c.layers.includes(l))))
      .map((c) => ({ c, all: `${c.name} ${c.ticker} ${c.does} ${c.signals.map((s) => `${s.kind} ${s.text}`).join(" ")}`.toLowerCase(), hits: layers.filter((l) => c.layers.includes(l)).length }))
      .filter(({ all }) => words.every((w) => all.includes(w)))
      // Companies in more of the chosen layers come first. The rest keeps the order of the agent.
      .sort((a, b) => b.hits - a.hits)
      .map(({ c }) => c);
  }, [companies, text, layers, kind]);
  const change = (f: () => void) => { f(); setShown(STEP); };
  return (
    <section>
      <div className="finder">
        <label>Name, ticker or subject<input type="search" value={text} placeholder="memory, NVDA, quantum" onChange={(e) => change(() => setText(e.target.value))} /></label>
        <div className="periods" role="group" aria-label="Layers">{[1, 2, 3, 4].map((l) => <button key={l} type="button" aria-pressed={layers.includes(l)} onClick={() => change(() => setLayers((x) => (x.includes(l) ? x.filter((y) => y !== l) : [...x, l])))}>Layer {l}: {LAYER[l]}</button>)}</div>
        <div className="periods" role="group" aria-label="Kind of company">{[["all", "All"], ["listed", "Listed on an exchange"], ["other", "Not listed, or not known"]].map(([k, n]) => <button key={k} type="button" aria-pressed={kind === k} onClick={() => change(() => setKind(k))}>{n}</button>)}</div>
      </div>
      <p className="note" aria-live="polite">{rows.length} {rows.length === 1 ? "company" : "companies"}.</p>
      <ul className="topics">{rows.slice(0, shown).map((c) => (
        <li key={c.id}>
          <div className="head"><h3>{c.name}{c.ticker && ` (${c.ticker})`}</h3><span className="score">{c.layers.map((l) => `Layer ${l}`).join(", ")}</span></div>
          <p>{c.does && `${c.does.replace(/\.$/, "")}. `}<span className="note">{c.review === "approved" ? "Reviewed." : "Not reviewed yet."}{c.layers.length > 1 && c.apart === 1 && " Its layers come from one SEC form."}</span></p>
          <ul>{c.signals.slice(0, 4).map((s) => <li key={s.kind + s.text}><Link href={s.page}>{s.kind}</Link>, {s.date}: {s.text}{s.url && <> <a href={s.url}>Source</a></>}</li>)}</ul>
          {c.signals.length > 4 && <details><summary>{c.signals.length - 4} more</summary><ul>{c.signals.slice(4).map((s) => <li key={s.kind + s.text}><Link href={s.page}>{s.kind}</Link>, {s.date}: {s.text}{s.url && <> <a href={s.url}>Source</a></>}</li>)}</ul></details>}
        </li>))}</ul>
      {rows.length > shown && <button type="button" className="more" onClick={() => setShown(shown + STEP)}>Show more</button>}
      {!rows.length && <p>No company fits. Try another word or fewer layers.</p>}
    </section>
  );
}
