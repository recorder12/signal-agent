"use client";
import { useState } from "react";
import { Line } from "@/components/Trends";
import { num, pct, tone } from "@/lib/format";
import type { Community, Riser } from "@/lib/spread";

/** What rises in one community, signal or not. */
export function Risers({ communities, rising }: { communities: Community[]; rising: Record<string, Riser[]> }) {
  const [id, setId] = useState(communities[0]?.id);
  const c = communities.find((x) => x.id === id);
  if (!c) return null;
  const rows = rising[c.id] ?? [];
  return (
    <section><h2>Rising in each community</h2>
      <p>Every keyword that rises, even when it is not a signal. The longest rises come first.</p>
      <div className="periods" role="group" aria-label="Community">
        {communities.map((x) => <button key={x.id} type="button" aria-pressed={x.id === id} onClick={() => setId(x.id)}>{x.name}</button>)}
      </div>
      <p className="note"><a href={c.url}>{c.name}</a>: {c.about}.</p>
      {rows.length ? <div className="scroll"><table className="words">
        <thead><tr><th>Keyword</th><th>Weeks in a row</th><th>People</th><th>Change</th><th>Half a year</th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.phrase}>
            <td><b>{r.name}</b>{r.plain && <span>{r.plain}</span>}{r.example && <a href={r.example.url}>{r.example.title}</a>}</td>
            <td>{r.streak}</td><td>{num(r.now)}</td><td className={tone(r.change)}>{r.change == null ? "New" : pct(r.change)}</td><td><Line values={r.weekly} /></td>
          </tr>))}</tbody>
      </table></div> : <p>Nothing rises here now.</p>}
      <p className="note">People are different people in each of the last four weeks, added up. Change compares their share with the twelve weeks before. “Weeks in a row” counts how long the four-week average has been going up.</p>
    </section>
  );
}
