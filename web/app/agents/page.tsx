import Link from "@/components/Link";
import type { ReactNode } from "react";
import { Cells } from "@/components/Layers";
import { Log } from "@/components/Log";
import { Line } from "@/components/Trends";
import { Score } from "@/components/TopicList";
import usage from "@/data/usage.json";
import { anchor } from "@/lib/anchor";
import { Hot, Kind } from "@/components/Mark";
import { shortDate } from "@/lib/startup";
import { newest, profiles } from "@/lib/startups";
import { companies } from "@/lib/companies";
import { about } from "@/lib/find";
import { num, pct, tone } from "@/lib/format";
import { layer1 } from "@/lib/layer1";
import { day, layer3, sectors } from "@/lib/layer3";
import { LAYERS } from "@/lib/layers";
import { NAME } from "@/lib/pick";
import { pickReports } from "@/lib/picks";
import { reports } from "@/lib/reports";
import { shortage, WAY, WAY_TONE } from "@/lib/shortage";
import { spread } from "@/lib/spread";
import { supervisor, VERDICT } from "@/lib/supervisor";

const ROWS = 6;

function Pane({ n, what, at, head, children }: { n: number; what: string; at?: string | null; head: string[]; children: ReactNode }) {
  const l = LAYERS[n - 1];
  return (
    <section className={`pane p${n}`}>
      <header><h2><Link href={`/layer-${n}`}><i>{n}</i>{l.name}</Link></h2><p>{what}</p>{at && <time dateTime={at}>{day(at)}</time>}</header>
      <table><thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead><tbody>{children}</tbody></table>
    </section>
  );
}

export default function Home() {
  const news = newest(6), brought = pickReports[0];
  const r = reports[0], s = supervisor;
  // Product names and rises that both models called not real do not belong on the first page.
  const rejected = new Set(Object.values(layer1?.checked ?? {}).filter((c) => c.final && !c.final.is_signal).map((c) => c.name));
  const judged = new Set(Object.values(layer1?.checked ?? {}).map((c) => c.name));
  const words = (layer1?.papers?.keywords.month.rising ?? []).filter((k) => k.kind !== "product" && k.kind !== "dataset" && !rejected.has(k.name)).slice(0, ROWS);
  const topics = (spread?.topics ?? []).slice(0, ROWS);
  const moves = sectors.filter((x) => x.yoy_3m != null).sort((a, b) => b.yoy_3m! - a.yoy_3m!).slice(0, ROWS);
  const short = (shortage?.bottlenecks ?? []).slice(0, ROWS);
  const met = (companies?.companies ?? []).filter((c) => c.apart > 1);
  return (
    <>
      <section className="week">
        <h1>{r ? <Link href={`/reports/${r.id}`}>{r.headline.replace(/\.$/, "")}</Link> : "The first weekly report is not written yet"}</h1>
        {r && <p><span>Week through {day(`${r.through}T12:00:00Z`)}</span><Link href={`/reports/${r.id}`}>Read the report</Link><a href={`/reports/signal-agent-${r.id}.pdf`} download>PDF</a>{r.ko && Object.keys(r.ko).length > 0 && <a href={`/reports/signal-agent-${r.id}-ko.pdf`} download>한국어 PDF</a>}</p>}
      </section>
      <div className="grid">
        <Pane n={1} what="Research keywords rising this month" at={layer1?.run_at} head={["Keyword", "Two years", "Papers", "Change"]}>
          {words.map((k) => <tr key={k.phrase}><td title={k.plain}><Link className="row-link" href={`/layer-1#${anchor(judged.has(k.name) ? "judged" : "word", k.name)}`}>{k.name}</Link></td><td><Line values={k.weekly} /></td><td>{num(k.now)}</td><td className={tone(k.change)}>{pct(k.change)}</td></tr>)}
        </Pane>
        <Pane n={2} what="Topics rising among experts" at={spread?.run_at} head={["Topic", "Half a year", "People", "Score"]}>
          {topics.map((t) => <tr key={t.phrase}><td title={t.plain}><Link className="row-link" href={`/layer-2#${anchor("topic", t.name)}`}>{t.name}</Link></td><td><Score values={t.history} /></td><td>{num(t.people)}</td><td><b>{t.score}</b></td></tr>)}
        </Pane>
        <Pane n={3} what="New business applications, against a year ago" at={layer3.run_at} head={["Sector", "Three years", "3 months", "Change"]}>
          {moves.map((x) => <tr key={x.code}><td><Link className="row-link" href={`/layer-3#${anchor("sector", x.name)}`}>{x.name}</Link></td><td><Line values={x.monthly.map((m) => m.applications)} /></td><td>{num(x.applications_3m)}</td><td className={tone(x.yoy_3m)}>{pct(x.yoy_3m)}</td></tr>)}
        </Pane>
        <Pane n={4} what="What is hard to get now" at={shortage?.run_at} head={["Product", "Companies", "Reports", "Direction"]}>
          {short.map((b) => <tr key={b.name}><td title={b.plain}><Link className="row-link" href={`/layer-4#${anchor("short", b.name)}`}>{b.name}</Link></td><td>{b.said_by}</td><td>{b.news.length}</td><td className={WAY_TONE[b.way]}>{WAY[b.way]}</td></tr>)}
        </Pane>
      </div>
      {brought && brought.picks.length > 0 && <section className="met"><div className="head"><h2>AI’s Picks this week</h2><Link href="/picks">Read why</Link></div>
        <ul>{brought.picks.map((p) => <li key={p.company}><Link href="/picks"><b>{p.name}</b><span className={`name-tag who-${p.by}`}>{NAME[p.by]}</span><span className="does">{p.does}</span></Link></li>)}</ul></section>}
      {news.length > 0 && <section className="met young"><div className="head"><h2>New on the startups we follow</h2><Link href="/memos">All {profiles.filter((p) => p.followed).length} followed startups</Link></div>
        <ul className="timeline">{news.map((e) => <li key={e.id + e.title}><time dateTime={e.date}>{shortDate(e.date)}</time><Kind k={e.kind} /><div><Link href={`/memos/${e.id}`}><b>{e.name}</b></Link> <Hot>{e.title}</Hot>.</div></li>)}</ul></section>}
      <section className="met">
        <div className="head"><h2>Companies named by more than one layer</h2><Link href="/search">All {companies?.companies.length ?? 0} companies</Link></div>
        <ul>{met.map((c) => <li key={c.id}><Link href={`/search?q=${encodeURIComponent(c.name)}`}><b>{c.name}</b><span className="ticker">{c.ticker}</span><span className={c.does ? "does" : "does soft"}>{about(c)}</span><Cells on={c.layers} /></Link></li>)}</ul>
      </section>
      <div className="grid low">
        <section><div className="head"><h2>Latest activity</h2><Link href="/activity">All activity</Link></div><Log only={5} /></section>
        <section><div className="head"><h2>System</h2><Link href="/supervisor">All checks</Link></div>
          <dl className="system">
            <div><dt>Supervisor</dt><dd className={s?.fail ? "down" : ""}>{!s ? "Not running yet" : `${s.decision ? VERDICT[s.decision.verdict] : "No verdict"}. ${s.pass} checks passed, ${s.fail} failed`}</dd></div>
            {([["Claude", usage.claude], ["Gemini", usage.gemini]] as const).map(([name, u]) => (
              <div key={name}><dt>{name} cost this month</dt><dd>${u.spent.toFixed(2)} of ${u.cap}<span className="bar"><i style={{ width: `${Math.min(100, (u.spent / u.cap) * 100)}%` }} /></span></dd></div>))}
          </dl>
        </section>
      </div>
    </>
  );
}
