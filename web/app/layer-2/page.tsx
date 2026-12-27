import { When } from "@/components/Guide";
import { Risers } from "@/components/Risers";
import { Score, STAGE, TopicList } from "@/components/TopicList";
import { Line } from "@/components/Trends";
import { Warning } from "@/components/Warning";
import { num } from "@/lib/format";
import { day } from "@/lib/layer3";
import { spread } from "@/lib/spread";

export const metadata = { title: "Spread" };

export default function Page() {
  const s = spread, topics = s?.topics ?? [], b = s?.backtest;
  const jackpots = topics.filter((t) => t.jackpot), early = topics.filter((t) => t.stage === "early" && !t.jackpot);
  const rest = topics.filter((t) => t.stage !== "early");
  const bad = s?.communities.filter((c) => s.sources[c.id].status !== "ok") ?? [];
  const compared = s?.communities.filter((c) => s.rising?.[c.id]) ?? [];
  return (
    <>
      <Warning agents={["Layer 2"]} />
      <section className="lead">
        <h1>Spread</h1>
        <p>New topics often start in small groups of experts. This page looks for the ones that rise slowly and steadily, in several groups, before the public notices.</p>
        <When id="communities" />
        {!s ? <p><b>Not running yet.</b> The first numbers appear after the first run.</p>
          : <p className="note">{s.loading ? "The past year of each community is still being read." : `Weeks through ${s.through}.`} Checked {day(s.run_at)}.{bad.length > 0 && ` Could not be read: ${bad.map((c) => c.name).join(", ")}. Last good data is shown.`} {s.note}</p>}
      </section>
      {topics.length > 0 && s && <>
        <section><h2>Several signs at once</h2>
          <p>Rising in two or more communities, named by an expert, and the public is only starting to look.</p>
          {jackpots.length ? <TopicList topics={jackpots} communities={s.communities} /> : <p><b>None now.</b> This should be rare.</p>}
        </section>
        <section><h2>Early rise</h2>
          <p>The score has been climbing for three weeks or more, without a sudden jump, and the public is not there yet.</p>
          {early.length ? <TopicList topics={early} communities={s.communities} /> : <p>None now.</p>}
        </section>
        <Risers communities={compared} rising={s.rising!} />
        {rest.length > 0 && <section><h2>Other topics followed</h2>
          <div className="scroll"><table>
            <thead><tr><th>Topic</th><th>Stage</th><th>Score</th><th>People</th><th>Communities rising</th><th>Experts</th><th>Score by week</th></tr></thead>
            <tbody>{rest.map((t) => <tr key={t.phrase}><td>{t.name}{(t.also?.length ?? 0) > 0 && <span className="note"> Same story: {t.also!.join(", ")}</span>}</td><td>{STAGE[t.stage]}</td><td>{t.score}</td><td>{num(t.people)}</td><td>{t.joined.length}</td><td>{t.expert_count}</td><td><Score values={t.history} /></td></tr>)}</tbody>
          </table></div>
        </section>}
      </>}
      {b && <section><h2>Would this have worked before?</h2>
        <p>The rule “it lasted” was tried on old topics, using only what people on Hacker News wrote in the first year. On {b.result.all} topics picked after the rule was fixed, it found {b.result.found} of the {b.result.stayed} that stayed, and gave a false alarm for {b.result.false_alarms} of the {b.result.faded} that faded.{b.result.right / b.result.all < 0.65 && <b> That is right for {b.result.right} of {b.result.all}, little better than guessing, so read a rise as something to look at and not as a forecast.</b>}</p>
        <p className="note">On the {b.chosen.all} topics used to choose the rule it found {b.chosen.found} of {b.chosen.stayed}, with {b.chosen.false_alarms} false alarms. We knew how all of them ended, and other tests need data that does not go back that far, so real life is harder.</p>
        <details><summary>All {b.rows.length} topics</summary><div className="scroll"><table>
          <thead><tr><th>Topic</th><th>From</th><th>Used to choose the rule</th><th>What happened</th><th>What the rule said</th><th>People, first year</th></tr></thead>
          <tbody>{b.rows.map((r) => <tr key={r.name}><td>{r.name}</td><td>{r.from.slice(0, 7)}</td><td>{r.fresh ? "No" : "Yes"}</td><td>{r.stayed ? "Stayed" : "Faded"}</td><td className={r.said === r.stayed ? "" : "down"}>{r.said ? `Lasting, in week ${r.week}` : "Not lasting"}{r.said === r.stayed ? "" : " (wrong)"}</td><td><Line values={r.weekly} /></td></tr>)}</tbody>
        </table></div></details>
      </section>}
      <section><h2>How the score works</h2>
        <ul>
          <li><b>30 points:</b> how many communities it rises in. One gives 10, two give 22, three or more give 30.</li>
          <li><b>25 points:</b> how many weeks in a row the talk has grown, up to eight.</li>
          <li><b>20 points:</b> how even the growth is. One loud week gets few points, because that is often advertising.</li>
          <li><b>15 points:</b> how many experts wrote about it in the last eight weeks.</li>
          <li><b>10 points:</b> the public starts to look, seen in readers of its Wikipedia page. A page that is already busy gives none.</li>
        </ul>
        <p>A topic becomes a signal only after four tests: enough different people, eight steady weeks without one loud one, two or more communities, and more new GitHub projects than the month before. Stars, likes and views of posts are never used, because they can be bought.</p>
        <p className="note">The points and limits are our own judgment. They are not proven, and a high score is not advice to invest.</p>
      </section>
      {s && <section><h2>Who is followed</h2>
        <h3>Communities</h3>
        <ul>{s.communities.map((c) => <li key={c.id}><a href={c.url}>{c.name}</a>: {c.about}. {s.sources[c.id].status === "ok" ? `${s.sources[c.id].weeks} weeks read.` : "Could not be read at the last check."}</li>)}</ul>
        <h3>Experts</h3>
        <p>{s.experts.map((e, i) => <span key={e.name}>{i > 0 && ", "}<a href={e.url}>{e.name}</a> ({e.field}{e.status === "ok" ? "" : ", could not be read"})</span>)}.</p>
        <p className="note">Only public posts are counted. Names of community members are not stored. Reddit and Blind are not used, because they do not let programs like this one read them.</p>
      </section>}
    </>
  );
}
