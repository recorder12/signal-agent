import { Meaning } from "@/components/Meaning";
import { Fold } from "@/components/Fold";
import { When } from "@/components/Guide";
import { Risers } from "@/components/Risers";
import { Tiles } from "@/components/Tiles";
import { STAGE, TopicList } from "@/components/TopicList";
import { Line } from "@/components/Trends";
import { Warning } from "@/components/Warning";
import { day } from "@/lib/layer3";
import { spread } from "@/lib/spread";

export const metadata = { title: "Spread" };

export default function Page() {
  const s = spread, topics = s?.topics ?? [], b = s?.backtest;
  const jackpots = topics.filter((t) => t.jackpot), early = topics.filter((t) => t.stage === "early" && !t.jackpot);
  const rest = topics.filter((t) => t.stage !== "early");
  const best = [...topics].sort((a, c) => c.score - a.score)[0];
  const bad = s?.communities.filter((c) => s.sources[c.id].status !== "ok") ?? [];
  const compared = s?.communities.filter((c) => s.rising?.[c.id]) ?? [];
  return (
    <>
      <Warning agents={["Layer 2"]} />
      <section className="lead">
        <h1>Spread</h1>
        <Meaning id="spread" />
        {s && topics.length > 0 && <Tiles rows={[{ label: "Highest score now", value: best.name, small: <><b>{best.score}</b> of 100, {STAGE[best.stage].toLowerCase()}</> }, { label: "Early rises", value: topics.filter((t) => t.stage === "early").length, small: `of ${topics.length} topics followed` }, { label: "Several signs at once", value: jackpots.length || "None" }, { label: "Followed", value: s.communities.length, small: `communities and ${s.experts.length} experts` }]} />}
        {!s ? <p><b>Not running yet.</b> The first numbers appear after the first run.</p>
          : <p className="note">{s.loading ? "The past year of each community is still being read." : `Weeks through ${s.through}.`} Checked {day(s.run_at)}.{bad.length > 0 && ` Could not be read: ${bad.map((c) => c.name).join(", ")}. Last good data is shown.`} {s.note}</p>}
        {b?.ages && !b.passed && <p className="note"><b>Nothing here is called a signal yet.</b> Our test of old topics could not tell what lasts.</p>}
        <When id="communities" />
      </section>
      {topics.length > 0 && s && <>
        <section><div className="head"><h2>Several signs at once</h2><p className="note">Two or more communities, an expert, and the public only starting to look</p></div>
          {jackpots.length ? <TopicList topics={jackpots} communities={s.communities} /> : <p className="soft">None now. This should be rare.</p>}
        </section>
        <section><div className="head"><h2>Early rise</h2><p className="note">Climbing for three weeks or more, without a sudden jump</p></div>
          {early.length ? <TopicList topics={early} communities={s.communities} /> : <p>None now.</p>}
        </section>
        <Risers communities={compared} rising={s.rising!} />
        {rest.length > 0 && <section><h2>Other topics followed</h2>
          <TopicList topics={rest} communities={s.communities} />
        </section>}
      </>}
      {b?.ages && <Fold title="Can early talk tell what will last?" side={b.passed ? "Partly" : "Not yet"}>
        <p><b>{b.passed ? "Partly." : "Not yet."}</b> We studied old topics on Hacker News and asked if they were still talked about in the third year. A rule was made with one part of them. The other {b.ages["26"].rule.all} were kept sealed until the rule was fixed, and then read once.</p>
        <div className="scroll"><table>
          <thead><tr><th>Sealed topics</th><th>Lasting ones found</th><th>False alarms</th><th>Right</th></tr></thead>
          <tbody>{(["26", "52"] as const).flatMap((age) => (["rule", "size_alone"] as const).map((k) => { const x = b.ages[age][k]; return <tr key={age + k}><td>After {age} weeks, {k === "rule" ? "our rule" : "only looking at size"}</td><td>{x.found} of {x.stayed}</td><td>{x.false_alarms} of {x.faded}</td><td>{x.right} of {x.all}</td></tr>; }))}</tbody>
        </table></div>
        {!b.passed && <p>After half a year our rule was no better than looking at size alone, so it failed the mark we had set before. Until a rule passes, <b>no topic here is called a signal</b>. A rise shows what people talk about now, not what will last.</p>}
        <details><summary>All {b.rows.length} sealed topics</summary><div className="scroll"><table>
          <thead><tr><th>Topic</th><th>From</th><th>Third year</th><th>Rule after 26 weeks</th><th>Rule after 52 weeks</th><th>People, first year</th></tr></thead>
          <tbody>{b.rows.map((r) => <tr key={r.name}><td>{r.name}</td><td>{r.from.slice(0, 7)}</td><td>{r.stayed ? "Lasted" : "Faded"}</td>{[r.said_26, r.said_52].map((x, i) => <td key={i} className={x === r.stayed ? "" : "down"}>{x ? "Will last" : "Will fade"}{x === r.stayed ? "" : " (wrong)"}</td>)}<td><Line values={r.weekly} /></td></tr>)}</tbody>
        </table></div></details>
        <p className="note">“Lasted” means its share of all posts was at least as large in the third year as in the first. The topics were picked by hand, so famous ones are too many. The <a href="https://github.com/recorder12/signal-agent/tree/main/research">rule, the mark and all numbers</a> are public.</p>
      </Fold>}
      <Fold title="How the score works">
        <ul>
          <li><b>30 points:</b> how many communities it rises in. One gives 10, two give 22, three or more give 30.</li>
          <li><b>25 points:</b> how many weeks in a row the talk has grown, up to eight.</li>
          <li><b>20 points:</b> how even the growth is. One loud week gets few points, because that is often advertising.</li>
          <li><b>15 points:</b> how many experts wrote about it in the last eight weeks.</li>
          <li><b>10 points:</b> the public starts to look, seen in readers of its Wikipedia page. A page that is already busy gives none.</li>
        </ul>
        <p>A topic becomes a signal only after four tests: enough different people, a proven sign that it will last, two or more communities, and more new GitHub projects than the month before. Stars, likes and views of posts are never used, because they can be bought.</p>
        <p className="note">The points and limits are our own judgment. They are not proven, and a high score is not advice to invest.</p>
      </Fold>
      {s && <Fold title="Who is followed" side={`${s.communities.length} communities, ${s.experts.length} experts`}>
        <h3>Communities</h3>
        <ul>{s.communities.map((c) => <li key={c.id}><a href={c.url}>{c.name}</a>: {c.about}. {s.sources[c.id].status === "ok" ? `${s.sources[c.id].weeks} weeks read.` : "Could not be read at the last check."}</li>)}</ul>
        <h3>Experts</h3>
        <p>{s.experts.map((e, i) => <span key={e.name}>{i > 0 && ", "}<a href={e.url}>{e.name}</a> ({e.field}{e.status === "ok" ? "" : ", could not be read"})</span>)}.</p>
        <p className="note">Only public posts are counted. Names of community members are not stored. Reddit and Blind are not used, because they do not let programs like this one read them.</p>
      </Fold>}
    </>
  );
}
