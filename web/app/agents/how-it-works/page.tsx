import Link from "@/components/Link";
import { LAYERS } from "@/lib/layers";
import { pickReports } from "@/lib/picks";
import { profiles, startups } from "@/lib/startups";
import { supervisor } from "@/lib/supervisor";

export const metadata = { title: "How it works", description: "How Signal Agent goes from public sources to an investment memo, what it does well and where it is weak." };

const ASKS: Record<number, string> = { 1: "What is rising in papers, patents and raises?", 2: "How many experts talk about it?", 3: "Where are people starting companies?", 4: "What can companies not get now?" };
const n = (x: number) => x.toLocaleString("en-US");

export default function Page() {
  const all = startups?.companies ?? [], nameless = all.filter((c) => !c.does).length, rows = profiles.reduce((a, p) => a + p.check.rows, 0), kept = profiles.reduce((a, p) => a + p.check.kept, 0);
  const followed = startups?.followed.length ?? 0, tests = supervisor ? supervisor.pass + supervisor.fail + supervisor.unknown : 0;
  const first = pickReports.at(-1), views = first?.picks.flatMap((p) => p.views) ?? [], stance = (s: string) => views.filter((v) => v.final === s).length;
  return (
    <>
      <section className="lead"><h1>How it works</h1>
        <p>Signal Agent is a team of AI agents that looks for new technologies and young companies, checks its own claims against sources, and brings investment memos. I built it to do the first part of a venture analyst’s work every day.</p>
        <p className="note"><a href="https://github.com/recorder12/signal-agent">See the code on GitHub</a></p></section>

      <section><h2>See it in five minutes</h2>
        <ol className="steps">
          <li><b><Link href="/picks">AI’s Picks</Link></b> Two analysts, Monet (Claude Opus) and Seurat (Gemini Neon), each choose sectors, then companies. Every reason is marked as coming from this site, from the web, or from the AI’s own judgment.</li>
          <li><b><Link href="/memos">Memos</Link></b> The company pages and the memos that are public. {followed} young companies are followed for funding, people, rivals and news. In a memo, both analysts give their own view.</li>
          <li><b><Link href="/search">Companies</Link></b> Type a topic or a company name to look through {n(all.length)} startups and the companies named in the data.</li>
          <li><b><Link href="/supervisor">Supervisor</Link></b> It shows which checks passed and which failed, including the ones that fail today.</li></ol></section>

      <section><h2>From public sources to an investment memo</h2>
        <p>Code counts, models read, and nothing is shown without a source or a label that says it is a judgment.</p>
        <div className="flow">
          <div className="part wide"><b>Public sources</b><span>arXiv, SEC filings, US patents, job postings, expert communities, Census, prices, news, Y Combinator and research grants</span></div>
          <i className="down" aria-hidden="true" />
          <div className="four">{LAYERS.map((l) => <Link key={l.n} className="part" href={`/layer-${l.n}`}><b>{l.n} {l.name}</b><span>{ASKS[l.n]}</span></Link>)}</div>
          <i className="down" aria-hidden="true" />
          <div className="three">
            <Link className="part" href="/memos"><b>Startups</b><span>One list from three sources. An agent researches them, and code looks for each quote on its page.</span></Link>
            <Link className="part main" href="/picks"><b>AI’s Picks, every week</b><span>Monet and Seurat work apart. Each chooses three sectors, then companies, then up to two for a memo.</span></Link>
            <div className="part"><b>Investment memo</b><span>Both read the same facts, judge alone, then answer each other once. Both views stay, and a person decides.</span></div></div>
          <Link className="part wide watch" href="/supervisor"><b>Supervisor</b><span>Compares the work of every agent with sources, run logs and API receipts that the agent cannot change.</span></Link></div>
        <p>The agents are plain Python, without an agent framework. GitHub Actions runs them on a schedule, MongoDB keeps the history, and a Next.js site shows the results. Layer 1 has no list of topics: it counts every phrase in every new arXiv paper, so it can find a field that I did not think of.</p></section>

      <section><h2>Why the output can be checked</h2><p>Agents fail in known ways. Each rule below is enforced by code, not by asking the model to be careful.</p>
        <dl className="rules">
          <div><dt>They invent facts</dt><dd>Research must come with a quote. Code opens the page and looks for the words, and a second model compares claim and quote. If a page cannot be opened, the site says so.</dd></div>
          <div><dt>They invent numbers</dt><dd>A sentence in a report or a pick is removed if its number is not in the facts it names.</dd></div>
          <div><dt>They mix fact and opinion</dt><dd>In the picks, a reason without a source is marked as judgment and may hold no number.</dd></div>
          <div><dt>They agree too easily</dt><dd>Two models from different companies judge alone first. They are never asked to agree.</dd></div>
          <div><dt>They say they did the work</dt><dd>The supervisor checks run logs, API receipts and a second count. It cannot turn a failed check into a pass.</dd></div>
          <div><dt>They overspend</dt><dd>The highest possible price of a call is reserved before the call. The caps are $25 a month for Claude and $20 for Gemini.</dd></div></dl></section>

      <section><h2>What it does well</h2><ul className="points">
        <li><b>It throws weak claims away.</b> On {profiles.length} company pages, {n(kept)} of {n(rows)} researched claims passed the proof. The rest are not shown.</li>
        {first && <li><b>It goes from a wide search to a decision.</b> The first weekly picks went from all layers to six sectors and {first.picks.length} memos, for $4.25 in model costs.</li>}
        {first && <li><b>It is hard to impress.</b> In those memos, {stance("watch")} of {views.length} final views were “watch”, {stance("invest")} “invest” and {stance("pass")} “pass”.</li>}
        <li><b>It runs without me.</b> A watcher looks eight times a day for missed runs and starts them again.</li></ul></section>

      <section><h2>Where it is weak</h2><ul className="points">
        <li><b>It has not proved that it can predict.</b> I tested if early talk in expert communities shows which topics last. On topics that were kept aside, the rule was right for 47 of 73, no better than simply choosing the topics with the most talk. So the site calls nothing a signal yet.</li>
        <li><b>It has no track record.</b> The first picks are from December 29, 2026. Nobody can know yet if they were good.</li>
        <li><b>Many startups are only a name.</b> {n(nameless)} of {n(all.length)} have no description, because an SEC form does not say what a company does. This favors Y Combinator companies, which describe themselves.</li>
        <li><b>It sees companies better than founders.</b> It does not yet read GitHub activity, product launches or web traffic.</li>
        {supervisor && <li><b>It still makes mistakes.</b> In the last check, {supervisor.pass} of {tests} tests passed. The <Link href="/supervisor">Supervisor</Link> page shows the rest.</li>}
        <li><b>It is built for one user.</b> Runs can start late on free scheduling, and the site reads files instead of a live database.</li></ul></section>

      <section><h2>What I would build next</h2><ol className="steps">
        <li><b>Founder signals</b> Add GitHub activity, launches and traffic, and link them to the papers and patents that are already counted.</li>
        <li><b>Better coverage</b> Find out what the nameless companies do, starting with those that raised money twice.</li>
        <li><b>A scoreboard</b> Compare the picks after 6 and 12 months with a simple rule, such as “choose the company that raised the most”. If the agents do not win, change them.</li>
        <li><b>A deal pipeline</b> Add notes from founder calls and my own decision to each memo, so the system learns where a person and the models differ.</li>
        <li><b>A real backend</b> Move from files to a SQL database and an API, so that a team can use it.</li></ol></section>

      <section><h2>How I built it</h2><p>The first commit of this version was on December 25, 2026. I wrote the specification, chose the rules, reviewed the results and decided what to throw away. I used Claude Code to write the code under my direction.</p></section>
    </>);
}
