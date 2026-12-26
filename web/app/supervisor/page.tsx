import { supervisor, type Status } from "@/lib/supervisor";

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
        <p>This agent does not believe the others. After every run it compares what they say with things they cannot edit: GitHub&#8217;s record of runs, the original sources, and the receipts of the model companies.</p>
        {s ? <p className="summary"><b>{s.fail ? `${s.fail} of ${s.pass + s.fail} checks failed.` : `All ${s.pass} checks passed.`}</b> {s.unknown > 0 && `${s.unknown} could not be checked. `}Last look: {time(s.at)}.</p>
          : <p><b>Not running yet.</b> Its first check will appear here.</p>}
        {s && s.restarted.length > 0 && <p>Started again because they missed a run: {s.restarted.join(", ")}.</p>}
      </section>
      {agents.map((a) => (
        <section key={a}><h2>{a}</h2>
          <ul className="checks">{s!.checks.filter((c) => c.agent === a).map((c) => (
            <li key={c.check} className={c.status}><span>{WORD[c.status]}</span><div><b>{c.check}</b><p>{c.detail}</p></div></li>
          ))}</ul>
        </section>
      ))}
      {s && s.history.length > 1 && (
        <section><h2>Earlier checks</h2>
          <div className="scroll"><table><thead><tr><th>Time</th><th>Passed</th><th>Failed</th><th>Could not check</th></tr></thead>
            <tbody>{s.history.slice(1, 31).map((h) => <tr key={h.at}><td>{time(h.at)}{h.problems.length > 0 && <small>{h.problems.join("; ")}</small>}</td><td>{h.pass}</td><td>{h.fail}</td><td>{h.unknown}</td></tr>)}</tbody></table></div>
        </section>
      )}
    </>
  );
}
