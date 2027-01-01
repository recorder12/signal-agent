"use client";
import { useState } from "react";
import { Hot } from "@/components/Mark";
import { shortDate, siteOf } from "@/lib/startup";
import type { Memo, Partner, Point } from "@/lib/memo";

const STANCE = { en: { invest: "Invest", watch: "Watch", pass: "Pass" }, ko: { invest: "투자", watch: "지켜보기", pass: "패스" } };
const SURE = { en: { low: "Low confidence", medium: "Medium confidence", high: "High confidence" }, ko: { low: "확신 낮음", medium: "확신 보통", high: "확신 높음" } };
const PARTS = { summary: ["In short", "요약"], company: ["The company", "회사"], problem: ["Problem and product", "문제와 제품"], market: ["Market", "시장"], why_now: ["Why now", "왜 지금인가"], team: ["Team", "팀"], traction: ["Traction", "성과"], funding: ["Funding so far", "지금까지의 투자"], competition: ["Competition", "경쟁"], risks: ["Risks", "위험"] } as const;
const W = {
  en: { head: "Investment memo", at: "Written", two: "Two partners, one set of facts", twoNote: "Both read the same numbered facts and wrote apart. Then each read the other view and answered once. Nobody made them agree.", agree: "They end with the same view.", differ: "They do not agree.",
    changed: "Changed from", kept: "Same view before and after the talk", yes: "Reasons for", no: "Reasons against", must: "What must be true", change: "What would change this view", talk: "Answer to the other partner", accept: "Accepts", dispute: "Disputes", ask: "What to ask the founders", missing: "What nobody could find",
    facts: "The facts and their sources", closed: "This page could not be opened by the program", record: "Public record", signal: "Signal of this site", made: "How this memo was made", print: "Print or save as PDF", source: "Source", full: "The full views", last: "Last round named by a page" },
  ko: { head: "투자 메모", at: "작성", two: "같은 자료, 두 개의 의견", twoNote: "두 모델이 번호가 붙은 같은 자료를 읽고 따로 의견을 썼습니다. 그다음 서로의 글을 읽고 한 번씩 답했습니다. 억지로 합의시키지 않았습니다.", agree: "최종 의견이 같습니다.", differ: "최종 의견이 다릅니다.",
    changed: "처음 의견:", kept: "토론 전후 의견이 같음", yes: "찬성하는 이유", no: "반대하는 이유", must: "성공하려면 사실이어야 하는 것", change: "의견이 바뀔 조건", talk: "상대 의견에 대한 답", accept: "받아들인 점", dispute: "반박한 점", ask: "파운더에게 물어볼 질문", missing: "찾지 못한 것",
    facts: "자료와 출처", closed: "프로그램이 열지 못한 페이지", record: "공공 기록", signal: "이 사이트의 신호", made: "이 메모를 만든 방법", print: "인쇄 또는 PDF 저장", source: "출처", full: "전체 의견", last: "발표된 마지막 라운드" },
};

/** The whole memo. Both final views stand first and side by side, and every statement leads to its facts. */
export function MemoView({ m, first = "en" }: { m: Memo; first?: "en" | "ko" }) {
  const both = Object.keys(m.ko ?? {}).length > 0;
  const [lang, setLang] = useState<"en" | "ko">(both ? first : "en");
  const w = W[lang], t = (x: string) => (lang === "ko" ? m.ko[x] ?? x : x), i = lang === "ko" ? 1 : 0;
  const Refs = ({ n }: { n: number[] }) => <span className="refs">{n.map((x) => <a key={x} href={`#fact-${x}`} title={t(m.facts[x - 1]?.text ?? "")}>{x}</a>)}</span>;
  const points = (rows: Point[]) => <ul>{rows.map((r) => <li key={r.text}><Hot>{t(r.text)}</Hot> <Refs n={r.facts} /></li>)}</ul>;
  const lines = (rows: string[]) => <ul>{rows.map((r) => <li key={r}>{t(r)}</li>)}</ul>;
  const questions = [...new Set(m.partners.flatMap((p) => p.first.questions))];
  const Verdict = ({ p }: { p: Partner }) => (
    <section className={`partner verdict s-${p.final.stance}`}><h3>{p.analyst ? <>{p.analyst} <small>{p.who}</small></> : p.who}</h3><p className="stance">{STANCE[lang][p.final.stance]}</p><p className="soft">{SURE[lang][p.final.confidence]}. {p.final.changed ? `${w.changed} ${STANCE[lang][p.first.stance]}` : w.kept}.</p>
      <p className="line-of">{t(p.final.line)}</p><p>{t(p.final.why)}</p></section>);
  return (
    <article className="memo" lang={lang}>
      <section className="lead">
        <p className="soft">{w.head}. {w.at} {shortDate(m.written_at.slice(0, 10))}{m.pick && <>. <a href="/agents/picks">AI’s Picks</a>, {m.pick.by}</>}</p>
        <h1>{m.name}</h1>
        <p>{t(m.does)}</p>
        <p className="note">{m.website && <a href={m.website}>{siteOf(m.website)}</a>}{m.stage && <> {w.last}: {m.stage.name}, {shortDate(m.stage.date)}</>}</p>
        <div className="row-of noprint">{both && <div className="periods" role="group" aria-label="Language">{([["en", "English"], ["ko", "한국어"]] as const).map(([k, n]) => <button key={k} type="button" aria-pressed={lang === k} onClick={() => setLang(k)}>{n}</button>)}</div>}
          <button type="button" className="more" onClick={() => window.print()}>{w.print}</button></div>
      </section>
      <section><div className="head"><h2>{w.two}</h2><p><b>{m.agree ? w.agree : w.differ}</b></p></div><p className="note">{w.twoNote}</p>
        <div className="partners">{m.partners.map((p) => <Verdict key={p.who} p={p} />)}</div></section>
      <section className="report">{Object.entries(PARTS).filter(([k]) => m.parts[k]?.length).map(([k, names]) => <div key={k} className={`memo-part ${k}`}><h3>{names[i]}</h3><p>{m.parts[k].map((r) => <span key={r.text}><Hot>{t(r.text)}</Hot> <Refs n={r.facts} /> </span>)}</p></div>)}</section>
      <section className="full"><h2>{w.full}</h2><div className="partners">{m.partners.map((p) => (
        <section className="partner" key={p.who}><h3>{p.analyst ? <>{p.analyst} <small>{p.who}</small></> : p.who}</h3><p className="soft">{STANCE[lang][p.first.stance]}: {t(p.first.line)}</p>
          <div className="pros"><h4>{w.yes}</h4>{points(p.first.for)}</div><div className="cons"><h4>{w.no}</h4>{points(p.first.against)}</div><h4>{w.must}</h4>{lines(p.first.must_be_true)}<h4>{w.change}</h4>{lines(p.first.change_my_mind)}
          <h4>{w.talk}</h4>{p.final.accept.map((r) => <p key={r.point}><b>{w.accept}:</b> {t(r.point)} <Refs n={r.facts} /></p>)}{p.final.dispute.map((r) => <p key={r.point}><b>{w.dispute}:</b> {t(r.point)}<br />{t(r.answer)} <Refs n={r.facts} /></p>)}</section>))}</div></section>
      <section className="report"><h2>{w.ask}</h2>{lines(questions)}{m.missing.length > 0 && <><h3>{w.missing}</h3>{lines(m.missing)}</>}</section>
      <section><h2>{w.facts}</h2><ol className="facts">{m.facts.map((f) => <li key={f.n} id={`fact-${f.n}`}><b>{f.n}</b><div>{t(f.text)} <span className="soft">{f.date && `${shortDate(f.date)}. `}{f.kind === "record" ? `${w.record}. ` : f.kind === "signal" ? `${w.signal}. ` : ""}{f.url && <a href={f.url}>{siteOf(f.url)}</a>}{f.state === "closed" && ` ${w.closed}.`}</span></div></li>)}</ol></section>
      <section><h2>{w.made}</h2><p className="note">{lang === "ko"
        ? `조사에서 나온 새 사실 ${m.check.facts_found}개 중 출처에서 확인된 ${m.check.facts_kept}개만 남겼습니다. 사실을 쓴 문장 ${m.check.sentences}개 중 ${m.check.removed}개는 근거가 부족해 지웠습니다. ${m.check.second_model ? "Gemini Flash-Lite가 문장마다 자료와 대조했습니다." : "두 번째 모델을 쓸 수 없어 문장을 교차 확인하지 못했습니다."} 두 의견은 AI의 판단이며 투자 권유가 아닙니다. 두 모델이 같은 자료를 읽었으므로, 자료에 없는 것은 둘 다 놓칠 수 있습니다. 한국어는 AI가 옮긴 것입니다.`
        : `${m.check.facts_kept} of ${m.check.facts_found} new facts stood on their pages, and the rest was dropped. ${m.check.removed} of ${m.check.sentences} factual sentences were removed for lack of proof. ${m.check.second_model ? "Gemini Flash-Lite compared each sentence with the facts." : "The second model was not available, so sentences were not cross-checked."} The two views are judgments of AI models and not advice to invest. Both read the same facts, so both can miss what the facts leave out.`}</p></section>
    </article>);
}
