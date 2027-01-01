"use client";
import { num, pct, tone } from "@/lib/format";
import { anchor } from "@/lib/anchor";
import { useEffect, useState } from "react";
import Link from "@/components/Link";
import type { Category, Keyword, Moves, Period } from "@/lib/layer1";

// The same tables show papers and patent applications.
export type Words = { noun: string; sent: string; all: string; groups: string; group: string; base: string; counted: string; about: string };
const PAPERS: Words = {
  noun: "Papers", sent: "Papers sent to arXiv", all: "all of arXiv", groups: "Research fields", group: "Field", base: "/layer-1", counted: "Every phrase in every title and abstract is counted. Change is corrected for the total number of papers.",
  about: "Fields are arXiv’s own. A linked field has its own keywords. A paper counts once, in its main field. Change here is the plain change in the number of papers, so holidays show.",
};

const PERIODS: { id: Period; label: string; span: string; before: string }[] = [
  { id: "week", label: "Week", span: "last week", before: "average of the 4 weeks before" },
  { id: "month", label: "Month", span: "last 4 weeks", before: "the 4 weeks before" },
  { id: "quarter", label: "Quarter", span: "last 13 weeks", before: "the 13 weeks before" },
  { id: "year", label: "Year", span: "last 52 weeks", before: "the 52 weeks before" },
];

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

function Keywords({ title, rows, year, field, words }: { title: string; rows: Keyword[]; year: boolean; field?: boolean; words: Words }) {
  const [all, setAll] = useState(false);
  // A link from the first page may lead to a row below the first ten.
  useEffect(() => { const id = decodeURIComponent(window.location.hash.slice(1)); if (id && rows.findIndex((r) => anchor("word", r.name) === id) >= 10) setAll(true); }, [rows]);
  if (!rows.length) return <div className="empty"><h3>{title}</h3><p className="soft">None moved more than chance explains.</p></div>;
  return (
    <div><h3>{title}</h3>
      <div className="scroll"><table className="words">
        <thead><tr><th>Keyword</th><th>{words.noun}</th><th>Change</th>{field && <th>In {words.all}</th>}{year && <th>Year on year</th>}<th>Two years</th></tr></thead>
        <tbody>{(all ? rows : rows.slice(0, 10)).map((r) => (
          <tr key={r.phrase} id={anchor("word", r.name)}>
            <td><b>{r.example ? <a href={r.example.url} title={`Example: ${r.example.title}`}>{r.name}</a> : r.name}</b>{r.plain && <span>{r.plain}</span>}{r.who && r.who.length > 0 && <span>Most from {r.who.map((w) => `${w.name} (${w.count})`).join(", ")}</span>}{r.in_papers && <span className="both">Also rising in papers{r.in_papers.change != null && `: ${pct(r.in_papers.change)}`} ({num(r.in_papers.now)} papers)</span>}</td>
            <td>{num(r.now)}</td><td className={tone(r.change)}>{r.change == null ? "New" : pct(r.change)}</td>{field && <td className={tone(r.everywhere)}>{r.everywhere == null ? "New" : pct(r.everywhere)}</td>}{year && <td className={tone(r.yoy)}>{r.yoy == null ? "New" : pct(r.yoy)}</td>}<td><Line values={r.weekly} /></td>
          </tr>))}</tbody>
      </table></div>
      {rows.length > 10 && <button type="button" className="more" onClick={() => setAll(!all)}>{all ? "Show the first 10" : `Show all ${rows.length}`}</button>}</div>
  );
}

export function Periods({ period, set, what = "Papers sent to arXiv" }: { period: Period; set: (p: Period) => void; what?: string }) {
  const p = PERIODS.find((x) => x.id === period)!;
  return (
    <section className="choose">
      <div className="periods" role="group" aria-label="Period">
        {PERIODS.map((x) => <button key={x.id} type="button" aria-pressed={x.id === period} onClick={() => set(x.id)}>{x.label}</button>)}
      </div>
      <p className="note">{what} in the {p.span}, compared with {p.before}{period !== "year" ? " and with the same weeks a year earlier" : ""}.</p>
    </section>
  );
}

function Lists({ moves, year, field, words }: { moves: { rising: Keyword[]; falling: Keyword[] }; year: boolean; field?: boolean; words: Words }) {
  const named = (r: Keyword) => r.kind === "product" || r.kind === "dataset";
  const names = [...moves.rising, ...moves.falling].filter(named);
  const single = [...moves.rising, ...moves.falling].filter((r) => r.one && !named(r));
  return (
    <div className="stack">
      <Keywords title="Rising" rows={moves.rising.filter((r) => !named(r) && !r.one)} year={year} field={field} words={words} />
      <Keywords title="Falling" rows={moves.falling.filter((r) => !named(r) && !r.one)} year={year} field={field} words={words} />
      {single.length > 0 && <details><summary>Mostly from one organisation ({single.length})</summary><Keywords title="One organisation filed at least 40% of these in the last four weeks" rows={single} year={year} field={field} words={words} /></details>}
      {names.length > 0 && <details><summary>Names of AI models, software and datasets ({names.length})</summary><Keywords title="Named products" rows={names} year={year} field={field} words={words} /></details>}
    </div>
  );
}

export function FieldTrends({ keywords, words = PAPERS }: { keywords: Moves; words?: Words }) {
  const [period, setPeriod] = useState<Period>("month");
  const year = period !== "year";
  return (
    <><Periods period={period} set={setPeriod} what={words.sent} />
      <section><h2>Keywords</h2>
        <Lists moves={keywords[period]} year={year} field words={words} />
        <p className="note">A keyword that rises here but not in {words.all} is moving in this field first.</p>
      </section></>
  );
}

export function Trends({ categories, keywords, fields, words = PAPERS }: { categories: Category[]; keywords: Moves; fields: string[]; words?: Words }) {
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
      <Periods period={period} set={setPeriod} what={words.sent} />
      <section>
        <h2>Keywords in {words.all}</h2>
        <Lists moves={keywords[period]} year={year} words={words} />
        <details className="when"><summary><u>How keywords are counted</u></summary><p>{words.counted}</p></details>
      </section>
      <section>
        <div className="head"><h2>{words.groups}</h2>
          <label className="sort">Sort by <select value={key} onChange={(e) => setSort(e.target.value as typeof sort)}><option value="change">Change</option>{year && <option value="yoy">Year on year</option>}<option value="now">{words.noun}</option></select></label></div>
        <div className="scroll"><table>
          <thead><tr><th>{words.group}</th><th>{words.noun}</th><th>Change</th>{year && <th>Year on year</th>}<th>Two years</th></tr></thead>
          <tbody>{[...(total ? [total] : []), ...shown].map((c) => {
            const s = c.periods[period];
            return <tr key={c.code} className={c.code === "ALL" ? "sum" : ""}><td>{fields.includes(c.code) ? <Link href={`${words.base}/${c.code}`}>{c.name}</Link> : c.name}</td><td>{num(s.now)}</td><td className={tone(s.change)}>{pct(s.change)}</td>{year && <td className={tone(s.yoy)}>{pct(s.yoy)}</td>}<td><Line values={c.weekly} /></td></tr>;
          })}</tbody>
        </table></div>
        {list.length > 24 && <button type="button" className="more" onClick={() => setAll(!all)}>{all ? "Show the first and last 12" : `Show all ${list.length}`}</button>}
        <details className="when"><summary><u>About these {words.groups.toLowerCase()}</u></summary><p>{words.about}</p></details>
      </section>
    </>
  );
}
