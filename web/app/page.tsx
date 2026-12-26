import Link from "next/link";
import { GapChart } from "@/components/GapChart";
import { day, layerC, pct, periodLabel, sectors } from "@/lib/layerC";

const LAYERS = [
  { id: "A", name: "Emerging technology", what: "Papers, filings, patents, funding and hiring", live: false },
  { id: "B", name: "Community spread", what: "How a topic moves between developer communities", live: false },
  { id: "C", name: "Business formation", what: "Where people are starting companies", live: true, href: "/layer-c" },
  { id: "D", name: "Bottlenecks", what: "Where supply is running short, and what comes next", live: false },
];

export default function Overview() {
  const census = layerC.census;
  const split = sectors.filter((s) => s.diverging).sort((a, b) => b.yoy_3m! - a.yoy_3m!);
  const lead = split[0];
  return (
    <>
      <section className="lead">
        {census && lead ? (
          <>
            <h1>{lead.name} business applications are up {pct(lead.yoy_3m).replace("+", "")}. Those likely to hire are {lead.employer_yoy_3m! < 0 ? "down" : "up"} {pct(lead.employer_yoy_3m).replace(/[+−]/, "")}.</h1>
            <p>
              US business applications, {periodLabel(census.latest_month)}, against the same months a year earlier.
              The gap fits a rise in companies started by one person, though applications alone cannot prove it.
            </p>
          </>
        ) : <h1>Four signals, checked against each other.</h1>}
      </section>
      {census && (
        <section>
          <div className="head">
            <h2>All applications and likely employers</h2>
            <p className="key"><span className="k dot" /> All <span className="k open" /> Likely employers</p>
          </div>
          <GapChart rows={split.length >= 4 ? split : sectors} />
          <p className="note">Sectors where total applications rose more than 5% while likely-employer applications fell. <Link href="/layer-c">See every sector</Link></p>
        </section>
      )}
      <section>
        <h2>The four layers</h2>
        <ul className="layers">
          {LAYERS.map((l) => (
            <li key={l.id} className={l.live ? "" : "off"}>
              <b>{l.id}</b>
              <div><strong>{l.href ? <Link href={l.href}>{l.name}</Link> : l.name}</strong><span>{l.what}</span></div>
              <em>{l.live ? `Checked ${day(layerC.sources.census?.checked_at ?? null)}` : "Not running yet"}</em>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
