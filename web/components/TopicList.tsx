import { anchor } from "@/lib/anchor";
import { num } from "@/lib/format";
import type { Community, Stage, Topic } from "@/lib/spread";

export const STAGE: Record<Stage, string> = { early: "Early rise", spreading: "Spreading", hot: "Already hot", fading: "Fading", watch: "Watching", quiet: "Quiet" };
const GATES = { appeared: "Enough people", lasted: "It will last", crossed: "Two communities", built: "People build it" } as const;

/** The score of each week on a fixed scale from 0 to 100. */
export function Score({ values }: { values: number[] }) {
  return (
    <svg className="line" viewBox="0 0 120 28" width="120" height="28" role="img" aria-label={`Score by week, from ${values[0]} to ${values[values.length - 1]}`}>
      <polyline points={values.map((v, i) => `${((i / Math.max(1, values.length - 1)) * 118 + 1).toFixed(1)},${(27 - (v / 100) * 26).toFixed(1)}`).join(" ")} />
    </svg>
  );
}

const trend = (name: string) => `https://trends.google.com/trends/explore?q=${encodeURIComponent(name.replace(/\s*\([^()]*\)\s*$/, ""))}`;

export function TopicList({ topics, communities }: { topics: Topic[]; communities: Community[] }) {
  const name = (id: string) => communities.find((c) => c.id === id)?.name ?? id;
  return (
    <div className="items">
      <p className="cols topic" aria-hidden="true"><span>Topic</span><span>Stage</span><span>Weeks up</span><span>People</span><span>Experts</span><span>Half a year</span><span>Score</span></p>
      {topics.map((t) => (
      <details key={t.phrase} id={anchor("topic", t.name)} className="line-item topic">
        <summary><b>{t.name}</b><span><span className={`tag ${t.stage === "early" || t.stage === "spreading" ? "k-raise" : t.stage === "hot" ? "k-people" : t.stage === "fading" ? "k-closed" : ""}`}>{STAGE[t.stage]}</span></span><span data-label="Weeks up">{t.streak}</span><span data-label="People">{num(t.people)}</span><span data-label="Experts">{t.expert_count}</span><Score values={t.history} /><b className="big">{t.score}</b></summary>
        <div className="inside">
          {t.plain && <p className="big-text">{t.plain}</p>}
          {(t.also?.length ?? 0) > 0 && <p>Same story: {t.also!.join(", ")}.</p>}
          <ol className="path">{t.path.map((p) => <li key={p.community}>{name(p.community)}, since {p.since}{p.now ? "" : " (no longer rising)"}</li>)}</ol>
          {t.experts.length > 0 && <p>Experts: {t.experts.map((m, i) => <span key={m.expert}>{i > 0 && ", "}<a href={m.url} title={m.title}>{m.expert}</a></span>)}</p>}
          <p className="gates">{(Object.keys(GATES) as (keyof typeof GATES)[]).map((g) => <span key={g} className={`tag ${t.gates[g] ? "k-raise" : t.gates[g] === false ? "k-closed" : ""}`}>{GATES[g]}: {t.gates[g] == null ? "not checked" : t.gates[g] ? "yes" : "no"}</span>)}</p>
          <p className="note">
            {t.wikipedia && t.views ? <>Wikipedia page <a href={`https://en.wikipedia.org/wiki/${encodeURIComponent(t.wikipedia.replaceAll(" ", "_"))}`}>{t.wikipedia}</a>: {num(t.views.slice(-4).reduce((a, b) => a + b, 0))} readers in four weeks.</> : t.public_checked ? "No Wikipedia page yet." : "Wikipedia could not be read."}
            {" "}<a href={trend(t.name)}>Google Trends</a>
          </p>
        </div>
      </details>))}
    </div>
  );
}
