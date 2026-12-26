"use client";
import { useState } from "react";
import { num, pct, tone } from "@/lib/format";
import type { Company } from "@/lib/patents";

export function Companies({ rows }: { rows: Record<"quarter" | "year", Company[]> }) {
  const [period, setPeriod] = useState<"quarter" | "year">("quarter");
  const quarter = period === "quarter";
  return (
    <section><h2>Who files most</h2>
      <div className="periods" role="group" aria-label="Period">
        <button type="button" aria-pressed={quarter} onClick={() => setPeriod("quarter")}>Quarter</button>
        <button type="button" aria-pressed={!quarter} onClick={() => setPeriod("year")}>Year</button>
      </div>
      <div className="scroll"><table>
        <thead><tr><th>Organisation</th><th>Applications</th><th>Change</th>{quarter && <th>Year on year</th>}</tr></thead>
        <tbody>{rows[period].map((r) => <tr key={r.name}><td>{r.name}</td><td>{num(r.now)}</td><td className={tone(r.change)}>{pct(r.change)}</td>{quarter && <td className={tone(r.yoy)}>{pct(r.yoy)}</td>}</tr>)}</tbody>
      </table></div>
      <p className="note">The first named applicant counts. Units of one group that file under different names are counted apart.</p>
    </section>
  );
}
