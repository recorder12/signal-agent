"use client";
import { useState } from "react";
import Link from "next/link";
import type { Category, Keyword, Moves, Period } from "@/lib/layer1";

const PERIODS: { id: Period; label: string; span: string; before: string }[] = [
  { id: "week", label: "Week", span: "last week", before: "average of the 4 weeks before" },
  { id: "month", label: "Month", span: "last 4 weeks", before: "the 4 weeks before" },
  { id: "quarter", label: "Quarter", span: "last 13 weeks", before: "the 13 weeks before" },
  { id: "year", label: "Year", span: "last 52 weeks", before: "the 52 weeks before" },
];
export const pct = (v?: number | null) => (v == null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}%`);
export const num = (v: number) => v.toLocaleString("en-US");
export const tone = (v?: number | null) => (v == null || v === 0 ? "" : v > 0 ? "up" : "down");

export function Line({ values }: { values: number[] }) {
  // Four-week averages: single weeks jump around holidays.
  const points = values.map((_, i) => { const w = values.slice(Math.max(0, i - 3), i + 1); return w.reduce((a, b) => a + b, 0) / w.length; });
  const top = Math.max(...points, 0.0001);
  return (
    <svg className="line" viewBox="0 0 120 28" width="120" height="28" aria-hidden="true">
      <polyline points={points.map((v, i) => `${((i / Math.max(1, points.length - 1)) * 118 + 1).toFixed(1)},${(26 - (v / top) * 24).toFixed(1)}`).join(" ")} />
    </svg>
  );
}

function Keywords({ title, rows, year, field }: { title: string; rows: Keyword[]; year: boolean; field?: boolean }) {
  if (!rows.length) return <><h3>{title}</h3><p>None moved more than chance explains.</p></>;
  return (
    <><h3>{title}</h3>
      <div className="scroll"><table className="words">
        <thead><tr><th>Keyword</th><th>Papers</th><th>Change</th>{field && <th>In all of arXiv</th>}{year && <th>Year on year</th>}<th>Two years</th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.phrase}>
            <td><b>{r.name}</b>{r.plain && <span>{r.plain}</span>}{r.example && <a href={r.example.url}>{r.example.title}</a>}</td>
            <td>{num(r.now)}</td><td className={tone(r.change)}>{r.change == null ? "New" : pct(r.change)}</td>{field && <td className={tone(r.everywhere)}>{r.everywhere == null ? "New" : pct(r.everywhere)}</td>}{year && <td className={tone(r.yoy)}>{r.yoy == null ? "New" : pct(r.yoy)}</td>}<td><Line values={r.weekly} /></td>
          </tr>))}</tbody>
      </table></div></>
  );
}

export function Periods({ period, set, what = "Papers sent to arXiv" }: { period: Period; set: (p: Period) => void; what?: string }) {
  const p = PERIODS.find((x) => x.id === period)!;
  return (
    <section>
      <div className="periods" role="group" aria-label="Period">
        {PERIODS.map((x) => <button key={x.id} type="button" aria-pressed={x.id === period} onClick={() => set(x.id)}>{x.label}</button>)}
      </div>
      <p className="note">{what} in the {p.span}, compared with {p.before}{period !== "year" ? " and with the same weeks a year earlier" : ""}.</p>
    </section>
  );
}

function Lists({ moves, year, field }: { moves: { rising: Keyword[]; falling: Keyword[] }; year: boolean; field?: boolean }) {
  const named = (r: Keyword) => r.kind === "product" || r.kind === "dataset";
  const names = [...moves.rising, ...moves.falling].filter(named);
  return (
    <div className="stack">
      <Keywords title="Rising" rows={moves.rising.filter((r) => !named(r))} year={year} field={field} />
      <Keywords title="Falling" rows={moves.falling.filter((r) => !named(r))} year={year} field={field} />
      {names.length > 0 && <details><summary>Names of AI models, software and datasets ({names.length})</summary><Keywords title="Named products" rows={names} year={year} field={field} /></details>}
    </div>
  );
}

export function FieldTrends({ keywords }: { keywords: Moves }) {
  const [period, setPeriod] = useState<Period>("month");
  const year = period !== "year";
  return (
    <><Periods period={period} set={setPeriod} />
      <section><h2>Keywords</h2>
        <Lists moves={keywords[period]} year={year} field />
        <p className="note">A keyword that rises here but not in all of arXiv is moving in this field first.</p>
      </section></>
  );
}

export function Trends({ categories, keywords, fields }: { categories: Category[]; keywords: Moves; fields: string[] }) {
  const [period, setPeriod] = useState<Period>("month");
  const [sort, setSort] = useState<"change" | "yoy" | "now">("change");
  const [all, setAll] = useState(false);
  const year = period !== "year";
  const key = !year && sort === "yoy" ? "change" : sort;
  const total = categories.find((c) => c.code === "ALL");
  const list = categories.filter((c) => c.code !== "ALL" && c.periods[period].before >= 5)
    .sort((a, b) => (b.periods[period][key] ?? -1e9) - (a.periods[period][key] ?? -1e9));
  const shown = all || list.length <= 24 ? list : [...list.slice(0, 12), ...list.slice(-12)];
  return (
    <>
      <Periods period={period} set={setPeriod} />
      <section>
        <h2>Keywords in all of arXiv</h2>
        <Lists moves={keywords[period]} year={year} />
        <p className="note">Every phrase in every title and abstract is counted. Change is corrected for the total number of papers.</p>
      </section>
      <section>
        <div className="head"><h2>Research fields</h2>
          <label className="sort">Sort by <select value={key} onChange={(e) => setSort(e.target.value as typeof sort)}><option value="change">Change</option>{year && <option value="yoy">Year on year</option>}<option value="now">Papers</option></select></label></div>
        <div className="scroll"><table>
          <thead><tr><th>Field</th><th>Papers</th><th>Change</th>{year && <th>Year on year</th>}<th>Two years</th></tr></thead>
          <tbody>{[...(total ? [total] : []), ...shown].map((c) => {
            const s = c.periods[period];
            return <tr key={c.code} className={c.code === "ALL" ? "sum" : ""}><td>{fields.includes(c.code) ? <Link href={`/layer-1/${c.code}`}>{c.name}</Link> : c.name}</td><td>{num(s.now)}</td><td className={tone(s.change)}>{pct(s.change)}</td>{year && <td className={tone(s.yoy)}>{pct(s.yoy)}</td>}<td><Line values={c.weekly} /></td></tr>;
          })}</tbody>
        </table></div>
        {list.length > 24 && <button type="button" className="more" onClick={() => setAll(!all)}>{all ? "Show the first and last 12" : `Show all ${list.length} fields`}</button>}
        <p className="note">Fields are arXiv&#8217;s own. A linked field has its own keywords. A paper counts once, in its main field. Change here is the plain change in the number of papers, so holidays show.</p>
      </section>
    </>
  );
}
