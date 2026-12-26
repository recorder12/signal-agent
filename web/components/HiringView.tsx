"use client";
import { useState } from "react";
import { Line, Periods } from "@/components/Trends";
import { pct, tone } from "@/lib/format";
import type { Occupation } from "@/lib/hiring";
import type { Period } from "@/lib/layer1";

export function Occupations({ rows }: { rows: Occupation[] }) {
  const [period, setPeriod] = useState<Period>("month");
  const [text, setText] = useState("");
  const year = period !== "year", fresh = period === "quarter" || period === "year";
  const list = rows.slice(1).filter((r) => r.name.toLowerCase().includes(text.toLowerCase()))
    .sort((a, b) => (b.periods[period].change ?? -1e9) - (a.periods[period].change ?? -1e9));
  return (
    <>
      <Periods period={period} set={setPeriod} what="Job postings" />
      <section><h2>Job postings by occupation</h2>
        <p><input type="search" placeholder="Find an occupation" aria-label="Find an occupation" value={text} onChange={(e) => setText(e.target.value)} /></p>
        <div className="scroll"><table>
          <thead><tr><th>Occupation</th><th>Index</th><th>Change</th>{year && <th>Year on year</th>}{fresh && <th>Change, new postings only</th>}<th>Two years</th></tr></thead>
          <tbody>{[rows[0], ...list].map((r) => {
            const s = r.periods[period];
            return <tr key={r.name} className={r === rows[0] ? "sum" : ""}><td>{r.name}</td><td>{s.now.toFixed(1)}</td><td className={tone(s.change)}>{pct(s.change)}</td>{year && <td className={tone(s.yoy)}>{pct(s.yoy)}</td>}{fresh && <td className={tone(s.new_change)}>{pct(s.new_change)}</td>}<td><Line values={r.weekly} /></td></tr>;
          })}</tbody>
        </table></div>
        <p className="note">The index is 100 for February 1, 2020 and is seasonally adjusted. It shows how postings changed, not how many there are, so two occupations cannot be compared in size. {fresh && "New postings are at most seven days old. "} Source: <a href="https://github.com/hiring-lab/job_postings_tracker">Indeed Hiring Lab</a>, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. The changes are calculated here.</p>
      </section>
    </>
  );
}
