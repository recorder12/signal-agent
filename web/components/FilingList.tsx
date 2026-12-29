"use client";
import { useState } from "react";
import { Hot } from "@/components/Mark";
import type { Highlight, Topic } from "@/lib/filings";

const FORM: Record<string, string> = { "8-K": "current report", "10-Q": "quarterly report", "10-K": "yearly report", "S-1": "registration for a share sale" };

export function FilingList({ highlights, topics }: { highlights: Highlight[]; topics: Topic[] }) {
  const [topic, setTopic] = useState("");
  const [high, setHigh] = useState(false);
  const count = (id: string) => highlights.filter((h) => h.topic === id).length;
  const rows = highlights.filter((h) => (!topic || h.topic === topic) && (!high || h.importance === "high"));
  const dates = [...new Set(rows.map((r) => r.date))];
  const name = Object.fromEntries(topics.map((t) => [t.id, t.name]));
  return (
    <section>
      <div className="periods" role="group" aria-label="Keyword group">
        <button type="button" aria-pressed={!topic} onClick={() => setTopic("")}>All {highlights.length}</button>
        {topics.map((t) => <button key={t.id} type="button" aria-pressed={topic === t.id} onClick={() => setTopic(t.id)}>{t.name} {count(t.id)}</button>)}
      </div>
      <label className="only"><input type="checkbox" checked={high} onChange={(e) => setHigh(e.target.checked)} /> Only high importance</label>
      {!rows.length && <p>No filing fits this choice.</p>}
      {dates.map((d) => (
        <div key={d} className="day"><h2>{new Date(`${d}T12:00:00Z`).toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", timeZone: "UTC" })}</h2>
          {rows.filter((r) => r.date === d).map((r) => (
            <article key={r.id} className="filing">
              <p className="tags-row"><b>{r.company}</b><span className="tag k-product">{name[r.topic]}</span>{r.importance === "high" && <span className="tag k-people">High importance</span>}</p>
              <h3><a href={r.url}><Hot>{r.what}</Hot></a></h3>
              <details><summary>Quote and details</summary>
              <p className="meta">{r.form}, {FORM[r.form] ?? "SEC filing"}{r.items?.length ? `: ${r.items.join("; ")}` : ""}</p>
              <blockquote>{r.quote}</blockquote>
              <p className="meta"><a href={r.url}>Open the filing</a>{r.also?.length ? `. Also filed by ${r.also.join(", ")}` : ""}</p></details>
            </article>
          ))}
        </div>
      ))}
    </section>
  );
}
