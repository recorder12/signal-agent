import Link from "next/link";
import activity from "@/data/activity.json";
import usage from "@/data/usage.json";
import { day, layer3 } from "@/lib/layer3";
import { layer1 } from "@/lib/layer1";
import { LAYERS } from "@/lib/layers";

const MODES: Record<string, string> = {
  not_started: "Not used yet.",
  running: "Within budget.",
  stopped: "Budget reached: Claude answers alone.",
  full: "Haiku checks, Sonnet gives third opinions.",
  economy: "Saving: no third opinions.",
  gemini_only: "Budget reached: results are not cross-checked.",
};
const CHECKED: Record<number, string | null | undefined> = { 1: layer1?.run_at, 3: layer3.run_at };
const when = (iso: string) => new Date(iso).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: "America/New_York", timeZoneName: "short" });

export default function Home() {
  return (
    <div className="main">
      <section>
        <h1>Activity</h1>
        <ol className="log">
          {activity.map((e, i) => (
            <li key={`${e.at}-${i}`} className={`l${e.layer} ${e.kind}`}>
              <Link href={`/layer-${e.layer}`} className="who">Layer {e.layer}</Link>
              <div><strong>{e.title}</strong>{e.detail && <p>{e.detail}</p>}<time dateTime={e.at}>{when(e.at)}</time></div>
            </li>
          ))}
        </ol>
      </section>
      <aside>
        <div><h2>Layers</h2>
          <ul className="state">{LAYERS.map((l) => (
            <li key={l.n}><span>{l.n}. {l.name}</span><span>{CHECKED[l.n] ? day(CHECKED[l.n]!) : "Not running yet"}</span></li>
          ))}</ul>
        </div>
        {([["Claude", usage.claude], ["Gemini", usage.gemini]] as const).map(([name, u]) => (
          <div key={name}><h2>{name} cost, {usage.month}</h2>
            <b>${u.spent.toFixed(2)}</b> of ${u.cap}
            <div className="bar"><i style={{ width: `${Math.min(100, (u.spent / u.cap) * 100)}%` }} /></div>
            {MODES[u.mode]}
          </div>
        ))}
      </aside>
    </div>
  );
}
