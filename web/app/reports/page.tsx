import Link from "next/link";
import { reports } from "@/lib/reports";

export const metadata = { title: "Weekly reports" };

export default function Page() {
  return (
    <section className="lead">
      <h1>Weekly reports</h1>
      <p>What was unusual each week. Claude writes the report from the counts, code checks every number, and Gemini checks every sentence.</p>
      {reports.length ? (
        <ul className="reports">{reports.map((r) => (
          <li key={r.id}><Link href={`/reports/${r.id}`}>{r.headline}</Link><span>{r.id}, data through {r.through} · <a href={`/reports/signal-agent-${r.id}.pdf`} download>PDF</a></span></li>
        ))}</ul>
      ) : <p><b>No report yet.</b> The first one appears after the first full week of data.</p>}
    </section>
  );
}
