import { Fold } from "@/components/Fold";
import { Tiles } from "@/components/Tiles";
import { supervisor, VERDICT, type Status } from "@/lib/supervisor";

export const metadata = { title: "Supervisor" };

const WORD: Record<Status, string> = { pass: "Passed", fail: "Failed", unknown: "Could not check", waiting: "Waiting" };
const time = (iso: string) => new Date(iso).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: "America/New_York", timeZoneName: "short" });

export default function Page() {
  const s = supervisor;
  const agents = [...new Set(s?.checks.map((c) => c.agent) ?? [])];
  return (
    <>
      <section className="lead">
        <h1>Supervisor</h1>
        <p>Claude checks the other agents against records they cannot edit.</p>
        {s ? <Tiles rows={[{ label: "Checks passed", value: `${s.pass} of ${s.pass + s.fail}` }, { label: "Failed", value: s.fail, tone: s.fail ? "down" : "" }, { label: "Could not check", value: s.unknown }, { label: "Last look", value: time(s.at) }]} />
          : <p><b>Not running yet.</b> Its first check will appear here.</p>}
        {s?.decision && <div className="decision"><h2>{VERDICT[s.decision.verdict]}</h2><p>{s.decision.summary}</p>
          {s.decision.findings.length > 0 && <ul>{s.decision.findings.map((f) => <li key={f.problem}><b>{f.agent}:</b> {f.problem}</li>)}</ul>}
          {s.decision.orders.length > 0 && <ul>{s.decision.orders.map((o) => <li key={o.agent}><b>Order: run {o.agent} again.</b> {o.why}</li>)}</ul>}
          <p className="note">{s.decision.by ? `Decided by ${s.decision.by}. It cannot overrule a failed check.` : "Claude did not decide this time."}</p></div>}
        {s && s.restarted.length > 0 && <p>Started again by the supervisor: {s.restarted.join(", ")}.</p>}
      </section>
      {agents.map((a) => { const rows = s!.checks.filter((c) => c.agent === a), bad = rows.filter((c) => c.status !== "pass"); return (
        <Fold key={a} title={a} open={bad.length > 0} side={bad.length ? <span className="down">{bad.length} of {rows.length} did not pass</span> : <span className="up">{rows.length} passed</span>}>
          <ul className="checks">{rows.map((c) => (
            <li key={c.check} className={c.status}><span><span className={`tag ${c.status === "pass" ? "k-raise" : c.status === "fail" ? "k-closed" : ""}`}>{WORD[c.status]}</span></span><div><b>{c.check}</b><p>{c.detail}</p></div></li>
          ))}</ul>
        </Fold>
      ); })}
      {s && s.history.length > 1 && (
        <Fold title="Earlier checks" side={`${Math.min(30, s.history.length - 1)} runs`}>
          <div className="scroll"><table><thead><tr><th>Time</th><th>Passed</th><th>Failed</th><th>Could not check</th></tr></thead>
            <tbody>{s.history.slice(1, 31).map((h) => <tr key={h.at}><td>{time(h.at)}{h.problems.length > 0 && <small>{h.problems.join("; ")}</small>}</td><td>{h.pass}</td><td>{h.fail}</td><td>{h.unknown}</td></tr>)}</tbody></table></div>
        </Fold>
      )}
    </>
  );
}
