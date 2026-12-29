"use client";
import { useState } from "react";
import { Line, Periods } from "@/components/Trends";
import { num, pct, tone } from "@/lib/format";
import type { Industry, Raise } from "@/lib/funding";
import type { Period } from "@/lib/layer1";

const WHY = { large: "Large for its industry", young: "Newly incorporated", rare: "Rare in its industry" } as const;
const usd = (v: number) => (!v ? "$0" : v >= 1e9 ? `$${(v / 1e9).toFixed(2)} billion` : v >= 1e6 ? `$${(v / 1e6).toFixed(1)} million` : `$${num(Math.round(v / 1000))} thousand`);

function reason(r: Raise) {
  const out = [];
  if (r.why.includes("large")) out.push(`Larger than ${r.larger_than}% of ${num(r.compared_with)} raises in its industry over the past year. The usual raise is ${usd(r.usual)}.`);
  if (r.why.includes("young")) out.push(`Incorporated in ${r.founded}. An older business can have a new legal company.`);
  if (r.why.includes("rare")) out.push(`Its industry had ${r.big_raises} raises of $10 million or more in the past year.`);
  return out.join(" ");
}

export function Raises({ rows }: { rows: Raise[] }) {
  const [why, setWhy] = useState<keyof typeof WHY | "">("");
  const [all, setAll] = useState(false);
  const chosen = rows.filter((r) => !why || r.why.includes(why));
  const shown = all ? chosen : chosen.slice(0, 20);
  return (
    <section>
      <h2>Unusual raises, last 45 days</h2>
      <div className="periods" role="group" aria-label="Reason">
        <button type="button" aria-pressed={!why} onClick={() => setWhy("")}>All {rows.length}</button>
        {(Object.keys(WHY) as (keyof typeof WHY)[]).map((k) => <button key={k} type="button" aria-pressed={why === k} onClick={() => setWhy(k)}>{WHY[k]} {rows.filter((r) => r.why.includes(k)).length}</button>)}
      </div>
      {!chosen.length && <p>None.</p>}
      {shown.map((r) => (
        <article key={r.id} className="filing">
          <h3>{r.name} <span className="sum-raised">{usd(r.sold)}</span></h3>
          <p className="tags-row">{r.why.map((k) => <span key={k} className="tag k-raise">{WHY[k as keyof typeof WHY]}</span>)}</p>
          {r.note?.found && <p>{r.note.does}</p>}
          {!r.note && <p className="soft">Not looked up yet.</p>}
          {r.note && !r.note.found && <p className="soft">No page could be matched to this company for certain.</p>}
          <details><summary>{r.industry}, {r.city}, {r.state}. Why it is unusual</summary>
            <p>{reason(r)}</p>
            {r.note?.found && <p>{r.note.investors && `Investors named: ${r.note.investors}. `}<small>From the web: {r.note.sources!.map((s, i) => <span key={s.url}>{i > 0 && ", "}<a href={s.url}>{s.title}</a></span>)}</small></p>}
            <p className="meta">Filed {r.date}. <a href={r.url}>Open the form</a></p>
          </details>
        </article>
      ))}
      {chosen.length > 20 && <button type="button" className="more" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${chosen.length}`}</button>}
    </section>
  );
}

export function Industries({ rows }: { rows: Industry[] }) {
  const [period, setPeriod] = useState<Period>("quarter");
  const year = period !== "year";
  const total = rows.filter((r) => r.name === "All companies"), funds = rows.filter((r) => r.name.startsWith("Funds,"));
  const list = rows.filter((r) => !total.includes(r) && !funds.includes(r) && Math.max(r.periods[period].count.before, r.periods[period].count.now) >= 10)
    .sort((a, b) => (b.periods[period].count.change ?? -1e9) - (a.periods[period].count.change ?? -1e9));
  return (
    <>
      <Periods period={period} set={setPeriod} what="Raises filed" />
      <section><h2>By industry</h2>
        <div className="scroll"><table>
          <thead><tr><th>Industry</th><th>Raises</th><th>Change</th>{year && <th>Year on year</th>}<th>Money raised</th><th>Change</th><th>Two years</th></tr></thead>
          <tbody>{[...total, ...list, ...funds].map((r) => {
            const { count: c, dollars: d } = r.periods[period];
            return <tr key={r.name} className={r.name === "All companies" ? "sum" : ""}><td>{r.name}</td><td>{num(c.now)}</td><td className={tone(c.change)}>{pct(c.change)}</td>{year && <td className={tone(c.yoy)}>{pct(c.yoy)}</td>}<td>{usd(d.now)}</td><td className={tone(d.change)}>{pct(d.change)}</td><td><Line values={r.weekly} /></td></tr>;
          })}</tbody>
        </table></div>
        <p className="note">Industries are the ones companies pick on the form. Money is what had been sold when the form was filed, so a raise that is still open counts only in part. Industries with fewer than 10 raises in the period are left out. One large raise can move an industry&#8217;s total.</p>
      </section>
    </>
  );
}
