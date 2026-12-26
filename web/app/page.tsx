import Link from "next/link";
import activity from "@/data/activity.json";
import usage from "@/data/usage.json";
import { day, layer3 } from "@/lib/layer3";
import { LAYERS } from "@/lib/layers";

const MODES: Record<string, string> = {
  not_started: "Claude has not been used yet.",
  full: "Haiku checks, Sonnet gives third opinions.",
  economy: "Saving: Haiku does both jobs.",
  gemini_only: "Budget reached: results are not cross-checked.",
};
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
            <li key={l.n}><span>{l.n}. {l.name}</span><span>{l.live ? day(layer3.sources.census?.checked_at ?? null) : "Not running yet"}</span></li>
          ))}</ul>
        </div>
        <div><h2>Claude cost, {usage.month}</h2>
          <b>${usage.spent.toFixed(2)}</b> of ${usage.cap}
          <div className="bar"><i style={{ width: `${Math.min(100, (usage.spent / usage.cap) * 100)}%` }} /></div>
          {MODES[usage.mode]}
        </div>
      </aside>
    </div>
  );
}
