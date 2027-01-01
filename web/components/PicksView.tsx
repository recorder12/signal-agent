"use client";
import Link from "@/components/Link";
import { useState } from "react";
import { Hot, Kind } from "@/components/Mark";
import { NAME, type Analyst, type PickReport, type Reason, type Track } from "@/lib/pick";
import { dollars, shortDate, siteOf } from "@/lib/startup";

const STANCE = { en: { invest: "Invest", watch: "Watch", pass: "Pass" }, ko: { invest: "투자", watch: "지켜보기", pass: "패스" } };
const SURE = { en: { low: "Low confidence", medium: "Medium confidence", high: "High confidence" }, ko: { low: "확신 낮음", medium: "확신 보통", high: "확신 높음" } };
const FROM = { en: { data: "This site", web: "Web", judgment: "Judgment" }, ko: { data: "이 사이트", web: "웹", judgment: "AI의 판단" } };
const EYE = {
  en: { monet: "Looks at the whole scene: which change opens a market now, and can this team catch it?", seurat: "Builds the picture from single dots: who pays, how much, and what speaks against it?" },
  ko: { monet: "전체 풍경을 봅니다. 어떤 변화가 지금 시장을 여는지, 이 팀이 그걸 잡을 수 있는지.", seurat: "점을 하나씩 모아 그림을 만듭니다. 누가 얼마를 내는지, 무엇이 반대 근거인지." },
};
const W = {
  en: { title: "AI’s Picks", about: "Every week two AI analysts look for promising sectors, then for young companies in them, and bring memos. They work apart.", memos: "Companies they brought", memosNote: "Both analysts judged each one after the research", read: "Read the memo", off: "This memo is not public", by: "Brought by", also: "Also chosen by",
    sectors: "Sectors and companies", why: "Why", against: "What speaks against it", firms: "Companies in it", web: "found on the web", dropped: "Chosen, but not brought", facts: "Facts and sources", closed: "not checked", record: "Track record", recordNote: "What happened to every pick since", none: "Nothing new yet",
    how: "How this is made", older: "Earlier weeks", raised: "raised since", when: "Written", through: "data through", firm: "Company", picked: "Brought", then: "View then", since: "Since then", print: "Print or save as PDF", all: "All weeks" },
  ko: { title: "AI’s Picks", about: "매주 AI 분석가 두 명이 유망한 섹터를 찾고, 그 안의 젊은 회사를 골라 메모를 가져옵니다. 두 분석가는 따로 일합니다.", memos: "가져온 회사", memosNote: "조사가 끝난 뒤 두 분석가가 각각 판단했습니다", read: "메모 읽기", off: "공개되지 않은 메모", by: "추천:", also: "함께 고름:",
    sectors: "섹터와 회사", why: "이유", against: "반대 근거", firms: "이 섹터의 회사", web: "웹에서 찾음", dropped: "골랐지만 가져오지 않은 회사", facts: "사실과 출처", closed: "확인 못 함", record: "성적표", recordNote: "추천한 회사에 그 뒤로 일어난 일", none: "아직 새 소식 없음",
    how: "만드는 방법", older: "지난 보고서", raised: "추가 투자 유치", when: "작성", through: "데이터 기준일", firm: "회사", picked: "추천일", then: "당시 의견", since: "그 뒤", print: "인쇄 또는 PDF 저장", all: "모든 보고서" },
};
type Lang = "en" | "ko";
const end = (x: string) => (/[.!?…]$/.test(x) ? x : `${x}.`);
// The first report said it in words too, next to the mark.
const own = (x: string) => { const y = x.replace(/^(?:in )?my (?:judgment|view)\s*[:,]\s*|^against the idea:\s*|^(?:제|나의|내) (?:판단|생각|견해|의견)(?:으로는|에는|에서는|로는)?\s*[:,]\s*/i, ""); return y[0].toUpperCase() + y.slice(1); };

export function PicksView({ r, memos, track, older }: { r: PickReport; memos: string[]; track: Track[]; older: { id: string; date: string; names: string[] }[] }) {
  const both = Object.keys(r.ko ?? {}).length > 0;
  const [lang, setLang] = useState<Lang>("en");
  const w = W[lang], t = (x: string) => (lang === "ko" ? r.ko[x] ?? x : x);
  const Reasons = ({ a, rows }: { a: Analyst; rows: Reason[] }) => <ul className="reasons">{rows.map((x) => <li key={x.text}><span className={`from f-${x.kind}`}>{FROM[lang][x.kind]}</span><span><Hot>{own(t(x.text))}</Hot> <span className="refs">{x.facts.map((n) => <a key={n} href={`#${a.id}-${n}`} title={t(a.facts[n - 1]?.text ?? "")}>{n}</a>)}</span></span></li>)}</ul>;
  return (
    <div className="picks" lang={lang}>
      <section className="lead">
        <h1>{w.title}</h1><p>{w.about}</p>
        <p className="note">{w.when} {shortDate(r.written_at.slice(0, 10))}, {w.through} {shortDate(r.through)}</p>
        <div className="row-of noprint">{both && <div className="periods" role="group" aria-label="Language">{([["en", "English"], ["ko", "한국어"]] as const).map(([k, n]) => <button key={k} type="button" aria-pressed={lang === k} onClick={() => setLang(k)}>{n}</button>)}</div>}
          <button type="button" className="more" onClick={() => window.print()}>{w.print}</button></div>
        <div className="team">{r.analysts.map((a) => <div key={a.id} className={`who-${a.id}`}><h2>{a.name} <small>{a.model}</small></h2><p className="says">{t(a.headline)}</p><p className="soft">{EYE[lang][a.id]}</p></div>)}</div>
      </section>
      <section><div className="head"><h2>{w.memos}</h2><p className="note">{w.memosNote}</p></div>
        <div className="brought">{r.picks.map((p) => (
          <article key={p.company} className={`brought-one who-${p.by}`}><p className="tags-row"><span className="name-tag">{w.by} {NAME[p.by]}</span>{p.also && <span className="soft">{w.also} {NAME[p.also]}</span>}</p>
            <h3><Link href={`/memos/${p.company}`}>{p.name}</Link>{p.stage && <span className="tag solid">{p.stage.name}</span>}</h3><p className="soft">{end(t(p.does))} {t(p.sector)}</p><p>{t(p.why)}</p>
            <dl className="two-views">{p.views.map((v) => <div key={v.analyst}><dt>{NAME[v.analyst]}</dt><dd><b className={`tag s-${v.final}`}>{STANCE[lang][v.final]}</b> {t(v.line)}</dd></div>)}</dl>
            <p className="foot">{memos.includes(p.memo) ? <Link className="more main" href={`/memo/${p.memo}`}>{w.read}</Link> : <span className="soft">{w.off}</span>}</p></article>))}</div>
        {r.stopped && <p className="note">{t(r.stopped)}</p>}
        {r.dropped.length > 0 && <details className="when"><summary><u>{w.dropped}: {r.dropped.length}</u></summary><ul>{r.dropped.map((d) => <li key={d.by + d.name}><b>{d.name}</b> ({NAME[d.by]}): {t(d.why)}</li>)}</ul></details>}</section>
      <section><h2>{w.sectors}</h2><div className="partners">{r.analysts.map((a) => (
        <div key={a.id} className={`partner who-${a.id}`}><h3 className="name-tag">{a.name}</h3>{a.sectors.map((s, i) => (
          <details key={s.name} className="sector" open={i === 0}><summary><b>{t(s.name)}</b><span className="soft">{SURE[lang][s.confidence]}</span><span className="line">{t(s.line)}</span></summary>
            <h4>{w.why}</h4><Reasons a={a} rows={s.why} />{s.against.length > 0 && <><h4>{w.against}</h4><Reasons a={a} rows={s.against} /></>}
            <h4>{w.firms}</h4><ul className="in-it">{s.companies.map((c) => <li key={c.id}><b>{c.url ? <a href={c.url}>{c.name}</a> : c.name}</b> <span className="soft">{end(t(c.does))}{c.raised > 0 && <> <mark>{dollars(c.raised)}</mark></>}{c.batch && ` YC ${c.batch}`}{c.web && ` (${w.web})`}</span><br />{t(c.why)}</li>)}</ul></details>))}</div>))}</div></section>
      <section><div className="head"><h2>{w.record}</h2><p className="note">{w.recordNote}</p></div><div className="scroll"><table className="left record"><thead><tr><th>{w.firm}</th><th>{w.picked}</th><th>{w.then}</th><th>{w.since}</th></tr></thead><tbody>
        {track.map((x) => <tr key={x.id + x.date}><td><Link href={`/memos/${x.id}`}><b>{x.name}</b></Link><small>{NAME[x.by]}{x.also && `, ${NAME[x.also]}`}</small></td><td>{shortDate(x.date)}</td><td><span className={`tag s-${x.stance}`}>{STANCE[lang][x.stance]}</span></td>
          <td>{x.raised > 0 && <><mark>{dollars(x.raised)}</mark> {w.raised}. </>}{x.news ? <><Kind k={x.news.kind} /> <a href={x.news.url}>{x.news.title}</a> <small>{shortDate(x.news.date)}</small></> : !x.raised && <span className="soft">{w.none}</span>}</td></tr>)}</tbody></table></div></section>
      {r.analysts.map((a) => <details key={a.id} className="fold sources"><summary><h2>{w.facts}: {a.name}</h2><span className="side">{a.facts.length}</span></summary><div className="inside"><ol className="facts">{a.facts.map((f) => <li key={f.n} id={`${a.id}-${f.n}`}><b>{f.n}</b><div>{own(t(f.text))} {f.kind === "data" ? <Link href={f.url}>Signal Agent</Link> : <a href={f.url}>{siteOf(f.url)}</a>}{f.state === "closed" && <span className="soft"> {w.closed}</span>}</div></li>)}</ol></div></details>)}
      <details className="fold"><summary><h2>{w.how}</h2></summary><div className="inside">{lang === "ko" ? <>
        <p>두 분석가는 같은 숫자를 보지만 따로 일하고, 서로 다른 눈으로 봅니다. 먼저 이 사이트의 데이터와 자신의 지식으로 섹터 후보를 냅니다. 그다음 Claude Haiku가 웹에서 찬성과 반대 근거, 그리고 회사를 찾습니다. 프로그램은 스타트업 목록에서 맞는 회사를 찾습니다. 이번 주에 살펴본 회사는 {r.analysts.map((a) => `${a.name} ${a.looked_at.companies}곳`).join(", ")}입니다.</p>
        <p>숫자는 근거로 단 사실에 있어야만 남습니다. 사실이 없는 문장은 “AI의 판단”으로 표시하고 숫자를 쓸 수 없습니다. 웹의 사실은 인용문이 실제 페이지에 있는지 프로그램이 확인합니다. {r.check.sentences}개 문장 중 {r.check.removed}개를 지웠습니다.</p>
        <p>추천한 회사를 조사한 뒤에는 의견이 바뀔 수 있습니다. 그래서 가져온 회사에도 “패스”가 나올 수 있습니다. AI의 판단이며 투자 권유가 아닙니다. 한국어는 AI가 옮긴 것입니다.</p></> : <>
        <p>Both analysts see the same numbers, work apart and look differently. First each names sectors from the data of this site and from what it knows. Then Claude Haiku searches the web for facts for and against, and for companies. Code looks through the list of startups. This week they chose from {r.analysts.map((a) => `${a.looked_at.companies} companies (${a.name})`).join(" and ")}.</p>
        <p>A number stays only if it stands in the facts that the reason names. A reason without a fact is marked as judgment and may hold no number. For facts from the web, code opens the page and looks for the words. {r.check.removed} of {r.check.sentences} sentences were removed.</p>
        <p>An analyst can change its mind after the research, so a company that was brought can still end with “Pass”. These are judgments of AI models and not advice to invest.</p></>}</div></details>
      {older.length > 0 && <section className="noprint"><h2>{w.older}</h2><ul className="reports">{older.map((o) => <li key={o.id}><Link href={`/picks/${o.id}`}>{shortDate(o.date)}</Link><span>{o.names.join(", ")}</span></li>)}</ul></section>}
    </div>);
}
