import Link from "next/link";
import { CAREER, FROM, TO } from "@/lib/career";
import { NAME } from "@/lib/pick";
import { pickReports } from "@/lib/picks";
import { reports } from "@/lib/reports";
import { profiles, startups } from "@/lib/startups";
import { supervisor } from "@/lib/supervisor";

const day = (x: string) => new Date(x).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "America/New_York" });

const now = new Date().getFullYear() + (new Date().getMonth() + 1) / 12;
const at = (y: number) => `${((y - FROM) / (TO - FROM)) * 100}%`;
const month = new Date().toLocaleDateString("en-US", { month: "long", year: "numeric", timeZone: "America/New_York" });

export default function Page() {
  const report = reports[0], picks = pickReports[0], followed = profiles.filter((p) => p.followed).length;
  const DOES = [
    ["/agents/layer-1", "Finds what is rising", "It counts new research papers, US patent applications, company filings, private raises and job postings, and compares them with the months before and the same time a year ago."],
    ["/agents/layer-2", "Hears what experts talk about", "It counts how many different people in expert communities pick up a new topic."],
    ["/agents/layer-4", "Looks for bottlenecks", "It reads which products companies cannot get, and who could solve that."],
    ["/agents/memos", "Follows startups", `${startups ? `${startups.count.companies.toLocaleString("en-US")} young companies are in the list, and ` : ""}${followed} are researched and followed: money, people, rivals and news.`],
    ["/agents/picks", "Writes investment memos", "Two AI analysts, Monet and Seurat, work apart. Each week they choose sectors and companies, then judge each other’s choices."],
    ["/agents/supervisor", "Checks itself", `A supervisor compares the agents’ work with records they cannot change.${supervisor ? ` In the last check, ${supervisor.pass} of ${supervisor.pass + supervisor.fail + supervisor.unknown} tests passed.` : ""}`],
  ] as const;
  return (
    <>
      <header className="bar"><a href="#top" className="me">Byeonggeon Kim</a><nav aria-label="Main"><a href="#agents">Signal Agent</a><a href="#work">Work</a><a href="#contact">Contact</a></nav></header>
      <main id="top">
        <section className="hero">
          <div className="say"><h1>Byeonggeon Kim</h1>
            <p className="line">I hunt for what’s next, and get there first.</p>
            <p>I was a physicist. Then I was a senior researcher in semiconductors, and then a software engineer. Now I am a proprietary trader in New York. My adventure goes on as a VC analyst.</p>
            <p className="go"><Link className="button" href="/agents">Open Signal Agent</Link><a href="https://www.linkedin.com/in/byeonggeon/">LinkedIn</a><a href="mailto:spinkbg@gmail.com">Email</a></p></div>
        </section>

        <section className="career" aria-label="Career by year">
          <p className="years" aria-hidden="true">{[2008, 2012, 2016, 2020, 2024, TO].map((y) => <span key={y} style={y === TO ? { right: 0 } : { left: at(y) }}>{y}</span>)}</p>
          <ul>{CAREER.map((c) => <li key={c.to}><a href={`#${c.to}`}><span><b>{c.name}</b>{c.text}</span>
            <i>{c.parts.map((x) => <em key={x.from} className={x.to ? undefined : "on"} style={{ left: at(x.from), width: `${(((x.to ?? now) - x.from) / (TO - FROM)) * 100}%` }} title={`${Math.floor(x.from)} to ${x.to ? Math.floor(x.to) : "now"}`} />)}</i></a></li>)}</ul>
          <p className="key"><em className="on" />What I do now, {month}</p>
        </section>

        <section id="agents" className="agents"><div className="wrap">
          <div className="top-row"><h2>Signal Agent</h2><p>I am building a system of AI agents that looks for new technologies and startups before they are well known. I design it and direct how it works. It runs on a schedule and shows its sources.</p><Link className="button" href="/agents">Open Signal Agent</Link></div>
          <ul className="does">{DOES.map(([href, name, text]) => <li key={href}><h3><Link href={href}>{name}</Link></h3><p>{text}</p></li>)}</ul>
          <div className="latest">
            {report && <div><h3>Latest weekly report</h3><p className="head"><Link href={`/agents/reports/${report.id}`}>{report.headline.replace(/\.$/, "")}</Link></p><p>{day(report.written_at)}</p></div>}
            {picks && <div><h3>Latest picks</h3><ul>{picks.picks.map((p) => <li key={p.company}><Link href="/agents/picks">{p.name}</Link> <span>{NAME[p.by]}, {p.sector}</span></li>)}</ul></div>}</div>
          <p className="fine">The agents use Claude and Gemini. Picks and memos are judgments of AI models, not advice to invest. <a href="https://github.com/recorder12/signal-agent">See the code</a></p></div></section>

        <section id="work" className="work"><h2>Work</h2>
          <article id="now"><p className="when">2026 to now</p><div><h3>Investing and AI agents</h3>
            <p><b>Proprietary trader, T3 Global.</b> I trade US stocks with the firm’s capital, since April 2026. I passed the FINRA SIE exam.</p>
            <p>I have invested my own money in US and Korean stocks for 15 years, and I was early in crypto.</p></div></article>
          <article id="code"><p className="when">2021 to 2025</p><div><h3>Software in New York</h3>
            <p><b>Backend developer, Koriny.</b> I joined this New York real estate platform at its founding stage and built the backend from end to end. Rebuilding its architecture improved performance by 200%.</p>
            <ul><li>I built the service that writes its <a href="https://koriny.com/market-report">market reports</a> on Manhattan, Brooklyn and Queens by itself.</li>
              <li>I automated LLC formation, cross-border banking and unit management for Korean clients.</li>
              <li>I integrated the OpenAI API into the platform.</li>
              <li>I worked with Python, Node.js, Nest.js, GraphQL, PostgreSQL, MySQL and MongoDB.</li></ul>
            <p><b>Founder, militaryrealtor.homes.</b> A rental platform for US military personnel in Pyeongtaek, South Korea, in 2025.</p></div></article>
          <article id="led"><p className="when">2016 to 2019</p><div><h3>LED semiconductors</h3>
            <p><b>Researcher, later senior researcher, Lumens, South Korea.</b> I worked on LED products from the first design and prototype to process development and defect analysis.</p>
            <ul><li>I am an inventor on 20 patents, three of them as first inventor.</li>
              <li>Tracking defects with statistics raised yield to 99% and cut costs by 50%.</li>
              <li>I took part in the early design of many products, and my optical simulations greatly reduced the cost of first samples.</li>
              <li>I did joint research with Samsung Electronics on an infrared LED for iris recognition, and with Samsung Display on quantum dot backlights.</li>
              <li>In new business development, I met dozens of startups and smaller companies to judge their technology.</li></ul></div></article>
          <article id="study"><p className="when">2011 to 2016</p><div><h3>Physics of thin films</h3>
            <p><b>Researcher, Thin Film Physics Lab, Kyungpook National University, South Korea.</b> I studied magnetic thin films and published four peer-reviewed papers, two as first author, in journals such as the Journal of Applied Physics and IEEE Transactions on Magnetics.</p></div></article>
        </section>

        <section className="asks"><h2>What I ask about a young company</h2><ul>
          <li><h3>Does the data support the claim?</h3><p>I check what a company claims about its technology against its own measurements.</p></li>
          <li><h3>What does it cost to make?</h3><p>A strong lab result is not yet a product. I look for where yield or reliability could limit it.</p></li>
          <li><h3>What must the customer change?</h3><p>I ask what it would replace, and what people would have to do differently to use it.</p></li></ul></section>

        <section className="also"><div id="education"><h2>Education</h2><p><b>Georgia Institute of Technology</b><br />M.S. in Computer Science, since 2023, in progress. Focus on machine learning.</p><p><b>Kyungpook National University</b><br />B.S. and M.S. in Physics. Ph.D. coursework completed.</p><p><b>University of California, Santa Cruz, Extension</b><br />Computer programming, 2020 to 2021.</p></div>
          <div><h2>Focus</h2><p>Materials, optics, semiconductors and AI infrastructure.</p><p>Python, TypeScript, SQL and systems of AI agents.</p><p>Korean and English.</p></div>
          <div id="nonprofit"><h2>Nonprofit leadership</h2><p><b>Board Director and CFO, Collegium Musicum New York</b><br />I help run this nonprofit orchestra, and I built its website for rehearsal schedules.</p></div></section>

        <section id="contact" className="contact"><h2>Building something new, or looking for it?</h2><p className="go"><a className="button" href="mailto:spinkbg@gmail.com">Write to me</a><a href="https://www.linkedin.com/in/byeonggeon/">LinkedIn</a><a href="https://github.com/recorder12">GitHub</a></p></section>
      </main>
    </>);
}
