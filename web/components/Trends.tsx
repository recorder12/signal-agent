"use client";
import { useState } from "react";
import type { Category, Keyword, Period } from "@/lib/layer1";

const PERIODS: { id: Period; label: string; span: string; before: string }[] = [
  { id: "week", label: "Week", span: "last week", before: "average of the 4 weeks before" },
  { id: "month", label: "Month", span: "last 4 weeks", before: "the 4 weeks before" },
  { id: "quarter", label: "Quarter", span: "last 13 weeks", before: "the 13 weeks before" },
  { id: "year", label: "Year", span: "last 52 weeks", before: "the 52 weeks before" },
];
const pct = (v?: number | null) => (v == null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}%`);
const num = (v: number) => v.toLocaleString("en-US");
const tone = (v?: number | null) => (v == null || v === 0 ? "" : v > 0 ? "up" : "down");

function Line({ values }: { values: number[] }) {
  // Four-week averages: single weeks jump around holidays.
  const points = values.map((_, i) => { const w = values.slice(Math.max(0, i - 3), i + 1); return w.reduce((a, b) => a + b, 0) / w.length; });
  const top = Math.max(...points, 0.0001);
  return (
    <svg className="line" viewBox="0 0 120 28" width="120" height="28" aria-hidden="true">
      <polyline points={points.map((v, i) => `${((i / Math.max(1, points.length - 1)) * 118 + 1).toFixed(1)},${(26 - (v / top) * 24).toFixed(1)}`).join(" ")} />
    </svg>
  );
}

function Keywords({ title, rows, year }: { title: string; rows: Keyword[]; year: boolean }) {
  if (!rows.length) return <><h3>{title}</h3><p>None moved more than chance explains.</p></>;
  return (
    <><h3>{title}</h3>
      <div className="scroll"><table className="words">
        <thead><tr><th>Keyword</th><th>Papers</th><th>Change</th>{year && <th>Year on year</th>}<th>Two years</th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.phrase}>
            <td><b>{r.name}</b>{r.plain && <span>{r.plain}</span>}{r.example && <a href={r.example.url}>{r.example.title}</a>}</td>
            <td>{num(r.now)}</td><td className={tone(r.change)}>{r.change == null ? "New" : pct(r.change)}</td>{year && <td className={tone(r.yoy)}>{r.yoy == null ? "New" : pct(r.yoy)}</td>}<td><Line values={r.weekly} /></td>
          </tr>))}</tbody>
      </table></div></>
  );
}

export function Trends({ categories, keywords }: { categories: Category[]; keywords: Record<Period, { rising: Keyword[]; falling: Keyword[] }> }) {
  const [period, setPeriod] = useState<Period>("month");
  const [sort, setSort] = useState<"change" | "yoy" | "now">("change");
  const [all, setAll] = useState(false);
  const p = PERIODS.find((x) => x.id === period)!, year = period !== "year";
  const key = !year && sort === "yoy" ? "change" : sort;
  const total = categories.find((c) => c.code === "ALL");
  const fields = categories.filter((c) => c.code !== "ALL" && c.periods[period].before >= 5)
    .sort((a, b) => (b.periods[period][key] ?? -1e9) - (a.periods[period][key] ?? -1e9));
  const shown = all || fields.length <= 24 ? fields : [...fields.slice(0, 12), ...fields.slice(-12)];
  return (
    <>
      <section>
        <div className="periods" role="group" aria-label="Period">
          {PERIODS.map((x) => <button key={x.id} type="button" aria-pressed={x.id === period} onClick={() => setPeriod(x.id)}>{x.label}</button>)}
        </div>
        <p className="note">Papers sent to arXiv in the {p.span}, compared with {p.before}{year ? " and with the same weeks a year earlier" : ""}.</p>
      </section>
      <section>
        <h2>Keywords</h2>
        <div className="stack"><Keywords title="Rising" rows={keywords[period].rising} year={year} /><Keywords title="Falling" rows={keywords[period].falling} year={year} /></div>
        <p className="note">Every phrase in every title and abstract is counted. Change is corrected for the total number of papers.</p>
      </section>
      <section>
        <div className="head"><h2>Research fields</h2>
          <label className="sort">Sort by <select value={key} onChange={(e) => setSort(e.target.value as typeof sort)}><option value="change">Change</option>{year && <option value="yoy">Year on year</option>}<option value="now">Papers</option></select></label></div>
        <div className="scroll"><table>
          <thead><tr><th>Field</th><th>Papers</th><th>Change</th>{year && <th>Year on year</th>}<th>Two years</th></tr></thead>
          <tbody>{[...(total ? [total] : []), ...shown].map((c) => {
            const s = c.periods[period];
            return <tr key={c.code} className={c.code === "ALL" ? "sum" : ""}><td>{c.name}</td><td>{num(s.now)}</td><td className={tone(s.change)}>{pct(s.change)}</td>{year && <td className={tone(s.yoy)}>{pct(s.yoy)}</td>}<td><Line values={c.weekly} /></td></tr>;
          })}</tbody>
        </table></div>
        {fields.length > 24 && <button type="button" className="more" onClick={() => setAll(!all)}>{all ? "Show the first and last 12" : `Show all ${fields.length} fields`}</button>}
        <p className="note">Fields are arXiv&#8217;s own. A paper counts once, in its main field. Change here is the plain change in the number of papers, so holidays show.</p>
      </section>
    </>
  );
}
