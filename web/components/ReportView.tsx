import Link from "@/components/Link";
import { Figure, type FigureData } from "@/components/Figure";
import { Hot } from "@/components/Mark";
import { Cells } from "@/components/Layers";
import type { Report, View } from "@/lib/reports";

const WORDS = {
  en: { all: "All four layers together", trends: "Trends worth watching", view: "AI's view", viewNote: "Claude's own reading of the facts. Not a fact and not a forecast.", because: "Based on", background: "Background", companies: "Companies that fit",
    firmNote: "They appear because the layers name them. This is not advice to invest.", updates: "What was updated", changes: "What changed", missing: "Not in this report", doubts: "What could make this wrong", watch: "What to check next", search: "Search all companies", open: "Open the page of" },
  ko: { all: "네 층을 함께 보면", trends: "눈여겨볼 흐름", view: "AI의 해석", viewNote: "사실이나 예측이 아니라, Claude가 자료를 읽고 낸 해석입니다.", because: "근거", background: "배경", companies: "맞는 기업",
    firmNote: "층에 이름이 나온 회사들입니다. 투자 권유가 아닙니다.", updates: "업데이트", changes: "달라진 점", missing: "이번에 빠진 것", doubts: "틀릴 수 있는 이유", watch: "다음에 확인할 것", search: "모든 기업 검색", open: "페이지 열기:" },
};
export type Lang = keyof typeof WORDS;

/** A report with one chapter for each layer and one for all together. */
export function ReportView({ r, lang }: { r: Report; lang: Lang }) {
  const w = WORDS[lang], t = (x: string) => (lang === "ko" ? r.ko?.[x] ?? x : x);
  const figure = (id: string) => { const f = r.figures?.find((x) => x.id === id); return f && <Figure key={f.id} f={{ ...f, title: t(f.title), note: t(f.note), ...("ref" in f && f.ref ? { ref: t(f.ref) } : {}) } as FigureData} />; };
  const views = (rows?: View[]) => rows && rows.length > 0 && (
    <div className="views"><h4>{w.view}</h4><p className="note">{w.viewNote}</p>
      {rows.map((i) => <div key={i.view}><p><Hot>{t(i.view)}</Hot></p><p className="note">{w.because}: {t(i.because)}</p>{i.background && i.source && <p className="note">{w.background}: {t(i.background)} <a href={i.source.url}>{i.source.title}</a></p>}</div>)}
    </div>
  );
  return (
    <div lang={lang}>
      <section className="report"><h2>{w.all}</h2>
        {r.trends!.length > 0 && <><h3>{w.trends}</h3>{r.trends!.map((x) => <div key={x.title}><h4>{t(x.title)}</h4><p><Hot>{t(x.text)}</Hot> <Cells on={x.layers} /></p></div>)}</>}
        {views(r.insights)}
        {r.companies!.length > 0 && <><h3>{w.companies}</h3><p className="note">{w.firmNote} <Link href="/search">{w.search}</Link></p>
          <ul className="firms">{r.companies!.map((c) => <li key={c.name}><div className="head"><h4>{c.name}{c.ticker && ` (${c.ticker})`}</h4><Cells on={c.layers} /></div><p><Hot>{t(c.why)}</Hot></p></li>)}</ul></>}
      </section>
      {r.chapters!.map((c) => (
        <details className="fold report chapter" key={c.layer}><summary><i>{c.layer}</i><h2>{t(c.title)}</h2><span className="side">{c.name}</span></summary><div className="inside">
          <p><Link href={`/layer-${c.layer}`}>{w.open} {c.name}</Link></p>
          <h3>{w.updates}</h3>{c.updates.map((p) => <p key={p}><Hot>{t(p)}</Hot></p>)}
          {c.changes.length > 0 && <><h3>{w.changes}</h3>{c.changes.map((p) => <p key={p}><Hot>{t(p)}</Hot></p>)}</>}
          {views(c.insights)}
          {c.figures?.map(figure)}
        </div></details>))}
      {r.missing!.length > 0 && <section className="report"><h2>{w.missing}</h2><ul>{r.missing!.map((m) => <li key={m.layer}>Layer {m.layer}, {m.name}: {t(m.why)}</li>)}</ul></section>}
      {r.doubts.length > 0 && <section className="report"><h2>{w.doubts}</h2><ul>{r.doubts.map((d) => <li key={d}><Hot>{t(d)}</Hot></li>)}</ul></section>}
      {r.watch.length > 0 && <section className="report"><h2>{w.watch}</h2><ul>{r.watch.map((d) => <li key={d}><Hot>{t(d)}</Hot></li>)}</ul></section>}
    </div>
  );
}
