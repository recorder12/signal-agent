import { Meaning } from "@/components/Meaning";
import { When } from "@/components/Guide";
import { Occupations } from "@/components/HiringView";
import { Sub } from "@/components/Sub";
import { Line } from "@/components/Trends";
import { num, pct, tone } from "@/lib/format";
import { Warning } from "@/components/Warning";
import { hiring } from "@/lib/hiring";
import { Tiles } from "@/components/Tiles";
import { day } from "@/lib/layer3";

export const metadata = { title: "Hiring" };

export default function Page() {
  const h = hiring, p = h?.postings, o = h?.openings;
  const records = p?.rows.slice(1).filter((r) => r.record) ?? [];
  const jobs = (p?.rows.slice(1) ?? []).filter((r) => r.periods.month.change != null).sort((a, b) => b.periods.month.change! - a.periods.month.change!);
  const bad = h && Object.values(h.sources).some((s) => s.status !== "ok");
  return (
    <>
      <Sub here="hiring" />
      <Warning agents={["Hiring"]} />
      <section className="lead">
        <h1>Hiring</h1>
        <Meaning id="hiring" />
        {p && <Tiles rows={[{ label: "All postings, four weeks", value: pct(p.rows[0].periods.month.change), tone: tone(p.rows[0].periods.month.change), small: <>{pct(p.rows[0].periods.month.yoy)} on a year ago</> }, jobs[0] && { label: "Fastest rise", value: jobs[0].name, small: <b className={tone(jobs[0].periods.month.change)}>{pct(jobs[0].periods.month.change)}</b> }, jobs.length > 1 && { label: "Largest fall", value: jobs.at(-1)!.name, small: <b className={tone(jobs.at(-1)!.periods.month.change)}>{pct(jobs.at(-1)!.periods.month.change)}</b> }, o && { label: `Open jobs, ${o.month}`, value: num(o.rows[0].openings) }]} />}
        {p && h ? <p className="note">{bad ? "Source error, showing last good data" : "Up to date"}, checked {day(h.sources.postings.checked_at)}. Indeed has published postings through {p.through}{o && `, the government openings through ${o.month}`}.</p>
          : <p><b>Not running yet.</b> The first numbers appear after the first run.</p>}
        <When id="hiring"><p>Job postings on Indeed can be compared by week. The government counts all job openings once a month.</p></When>
      </section>
      {p && <section><h2>Unusual moves</h2>
        <p>Occupations whose last four weeks changed more than any other four weeks in two years.</p>
        {records.length ? <ul className="plain">{records.map((r) => <li key={r.name}><b>{r.name}:</b> <span className={tone(r.periods.month.change)}>{pct(r.periods.month.change)}</span> against the four weeks before, the largest {r.record} in two years.</li>)}</ul> : <p>None right now.</p>}
      </section>}
      {h?.ai && <section><h2>Postings that mention AI</h2>
        <div className="scroll"><table>
          <thead><tr><th>Mention</th><th>Share of US postings</th><th>13 weeks before</th><th>A year before</th><th>Two years</th></tr></thead>
          <tbody>{Object.entries(h.ai).map(([name, a]) => <tr key={name}><td>{name}</td><td>{a.share.toFixed(2)}%</td><td>{a.quarter_ago.toFixed(2)}%</td><td>{a.year_ago.toFixed(2)}%</td><td><Line values={a.weekly} /></td></tr>)}</tbody>
        </table></div>
        <p className="note">Through {Object.values(h.ai)[0].through}. Updated once a month. Source: <a href="https://github.com/hiring-lab/ai-tracker">Indeed Hiring Lab AI Tracker</a>, CC BY 4.0.</p>
      </section>}
      {p && <Occupations rows={p.rows} />}
      {o && <section><h2>Job openings by industry, {o.month}</h2>
        <div className="scroll"><table>
          <thead><tr><th>Industry</th><th>Open jobs</th><th>From the month before</th><th>Year on year</th><th>Last 3 months, year on year</th><th>Two years</th></tr></thead>
          <tbody>{o.rows.map((r, i) => <tr key={r.code} className={i ? "" : "sum"}><td>{r.name}</td><td>{num(r.openings)}</td><td className={tone(r.month_change)}>{pct(r.month_change)}</td><td className={tone(r.yoy)}>{pct(r.yoy)}</td><td className={tone(r.yoy_3m)}>{pct(r.yoy_3m)}</td><td><Line values={r.monthly} /></td></tr>)}</tbody>
        </table></div>
        <p className="note">Seasonally adjusted. The newest month is preliminary and comes from a survey, so small changes may mean nothing. Source: US Bureau of Labor Statistics, <a href="https://www.bls.gov/jlt/">Job Openings and Labor Turnover Survey</a>.</p>
      </section>}
    </>
  );
}
