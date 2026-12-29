import { Meaning } from "@/components/Meaning";
import type { Metadata } from "next";
import { Warning } from "@/components/Warning";
import { Line } from "@/components/Trends";
import { GapChart } from "@/components/GapChart";
import { Tiles } from "@/components/Tiles";
import { anchor } from "@/lib/anchor";
import { tone } from "@/lib/format";
import { day, layer3, num, pct, periodLabel, sectors, total, type CtRow } from "@/lib/layer3";

export const metadata: Metadata = { title: "Business formation" };

const LABEL = { ok: "Up to date", pending: "Waiting for first run", source_error: "Source error, showing last good data" } as const;

function CtTable({ title, rows }: { title: string; rows: CtRow[] }) {
  return (
    <div>
      <h3>{title}</h3>
      <table><thead><tr><th>Industry</th><th>Year ago</th><th>Now</th><th>Change</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.code}><td>{r.name}</td><td>{num(r.before)}</td><td>{num(r.now)}</td><td className={tone(r.yoy)}>{pct(r.yoy)}</td></tr>)}</tbody>
      </table>
    </div>
  );
}

export default function Layer3Page() {
  const { census, connecticut, sources } = layer3;
  const rows = [...sectors].sort((a, b) => b.applications_3m - a.applications_3m);
  const moved = rows.filter((r) => r.yoy_3m != null).sort((a, b) => b.yoy_3m! - a.yoy_3m!);
  const hasYear = rows.some((r) => r.yoy_12m != null);
  return (
    <>
      <Warning agents={["Layer 3"]} />
      <section className="lead">
        <h1>Business formation</h1>
        <Meaning id="formation" />
        <Tiles rows={[moved[0] && { label: "Fastest growing sector", value: moved[0].name, small: <><b className="up">{pct(moved[0].yoy_3m)}</b> on a year ago</> }, total && { label: "Applications, 3 months", value: num(total.applications_3m), small: <><span className={tone(total.yoy_3m)}>{pct(total.yoy_3m)}</span> on a year ago</> }, total && { label: "Likely employers", value: pct(total.employer_yoy_3m), tone: tone(total.employer_yoy_3m), small: "on a year ago" }, moved.length > 1 && { label: "Weakest sector", value: moved.at(-1)!.name, small: <span className={tone(moved.at(-1)!.yoy_3m)}>{pct(moved.at(-1)!.yoy_3m)}</span> }]} />
        <p className="note">Census {LABEL[sources.census.status].toLowerCase()}, data through {census?.latest_month ?? "–"}, checked {day(sources.census.checked_at)}. Connecticut {LABEL[sources.connecticut.status].toLowerCase()}{sources.connecticut.checked_at && `, checked ${day(sources.connecticut.checked_at)}`}.</p>
        <details className="when"><summary>An application is a plan, not an open business. <u>About this data</u></summary><p>These are applications for a US employer ID number. They are not seasonally adjusted, so every comparison uses the same months of the previous year. Census counts all food-service applications as likely employers.</p></details>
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
                <thead><tr><th>Sector</th><th>Applications, 3 mo.</th><th>Share</th><th>All, vs year ago</th><th>Likely employers</th><th>Latest month</th>{hasYear && <th>12 months</th>}<th>Three years</th></tr></thead>
                <tbody>
                  {[...(total ? [total] : []), ...rows].map((s) => (
                    <tr key={s.code} id={anchor("sector", s.name)} className={s.code === "TOTAL" ? "sum" : ""}>
                      <td>{s.name}{s.direction_changed && <small>Direction changed</small>}</td>
                      <td>{num(s.applications_3m)}</td><td>{s.share_pct?.toFixed(1)}%</td>
                      <td className={tone(s.yoy_3m)}>{pct(s.yoy_3m)}</td><td className={tone(s.employer_yoy_3m)}>{pct(s.employer_yoy_3m)}</td><td className={tone(s.yoy_1m)}>{pct(s.yoy_1m)}</td>{hasYear && <td className={tone(s.yoy_12m)}>{pct(s.yoy_12m)}</td>}<td><Line values={s.monthly.map((m) => m.applications)} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
      <section>
        <h2>Connecticut, by detailed industry</h2>
        {connecticut ? (
          <><p>New companies formed in the state, {connecticut.from} to {connecticut.to}. One state, not a national figure.</p>
            <div className="two"><CtTable title="Rising" rows={connecticut.rising} /><CtTable title="Falling" rows={connecticut.falling} /></div></>
        ) : <p>This table fills in after the first automatic run.</p>}
      </section>
    </>
  );
}
