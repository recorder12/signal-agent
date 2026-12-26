import type { Metadata } from "next";
import { Warning } from "@/components/Warning";
import { GapChart } from "@/components/GapChart";
import { day, layer3, num, pct, periodLabel, sectors, total, type CtRow } from "@/lib/layer3";

export const metadata: Metadata = { title: "Business formation" };

const LABEL = { ok: "Up to date", pending: "Waiting for first run", source_error: "Source error, showing last good data" } as const;

function CtTable({ title, rows }: { title: string; rows: CtRow[] }) {
  return (
    <div>
      <h3>{title}</h3>
      <table><thead><tr><th>Industry</th><th>Year ago</th><th>Now</th><th>Change</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.code}><td>{r.name}</td><td>{num(r.before)}</td><td>{num(r.now)}</td><td>{pct(r.yoy)}</td></tr>)}</tbody>
      </table>
    </div>
  );
}

export default function Layer3Page() {
  const { census, connecticut, sources } = layer3;
  const rows = [...sectors].sort((a, b) => b.applications_3m - a.applications_3m);
  const hasYear = rows.some((r) => r.yoy_12m != null);
  return (
    <>
      <Warning agents={["Layer 3"]} />
      <section className="lead">
        <h1>Business formation</h1>
        <p>Applications for a US employer ID number, by sector. An application is an intention to start a business, not an open business.</p>
        <ul className="sources">
          <li><b>Census BFS</b> {LABEL[sources.census.status]} · data through {census?.latest_month ?? "–"} · checked {day(sources.census.checked_at)}</li>
          <li><b>Connecticut registry</b> {LABEL[sources.connecticut.status]}{sources.connecticut.checked_at && ` · checked ${day(sources.connecticut.checked_at)}`}</li>
        </ul>
      </section>
      {census && (
        <>
          <section>
            <div className="head"><h2>Change by sector, {periodLabel(census.latest_month)}</h2>
              <p className="key"><span className="k dot" /> All <span className="k open" /> Likely employers</p></div>
            <GapChart rows={sectors} />
          </section>
          <section>
            <h2>Every sector</h2>
            <div className="scroll">
              <table>
                <thead><tr><th>Sector</th><th>Applications, 3 mo.</th><th>Share</th><th>All, vs year ago</th><th>Likely employers</th><th>Latest month</th>{hasYear && <th>12 months</th>}</tr></thead>
                <tbody>
                  {[...(total ? [total] : []), ...rows].map((s) => (
                    <tr key={s.code} className={s.code === "TOTAL" ? "sum" : ""}>
                      <td>{s.name}{s.direction_changed && <small>Direction changed</small>}</td>
                      <td>{num(s.applications_3m)}</td><td>{s.share_pct?.toFixed(1)}%</td>
                      <td>{pct(s.yoy_3m)}</td><td>{pct(s.employer_yoy_3m)}</td><td>{pct(s.yoy_1m)}</td>{hasYear && <td>{pct(s.yoy_12m)}</td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="note">Not seasonally adjusted, so every comparison uses the same months of the previous year. Census counts all food-service applications as likely employers.</p>
          </section>
        </>
      )}
      <section>
        <h2>Connecticut, by detailed industry</h2>
        {connecticut ? (
          <><p>New companies formed in the state, {connecticut.from} to {connecticut.to}. One state, so treat it as a close-up, not a national figure.</p>
            <div className="two"><CtTable title="Rising" rows={connecticut.rising} /><CtTable title="Falling" rows={connecticut.falling} /></div></>
        ) : <p>This table fills in after the first automatic run.</p>}
      </section>
    </>
  );
}
