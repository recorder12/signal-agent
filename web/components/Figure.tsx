"use client";
import { useState } from "react";

type Row = { name: string; value: number; ref?: number };
type Panel = { name: string; series: { name: string; values: number[] }[] };
export type FigureData = { id: string; title: string; note: string; unit: string } & (
  | { kind: "bars"; ref: string | null; rows: Row[] } | { kind: "lines"; panels: Panel[]; weeks: string[] });

const label = (v: number, unit: string) => (unit === "%" ? `${v.toFixed(1)}%` : `${unit === "$M" ? "$" : ""}${Math.round(v).toLocaleString("en-US")}${unit === "$M" ? "M" : ""}`);
const month = (d: string) => new Date(`${d}T12:00:00Z`).toLocaleDateString("en-US", { month: "short", year: "numeric", timeZone: "UTC" });

function ticks(top: number) {
  const size = 10 ** String(Math.trunc(Math.max(top, 1))).length / 100;
  for (const m of [1, 10]) for (const s of [1, 2, 2.5, 5]) {
    const step = s * size * m;
    if (top / step <= 4) return Array.from({ length: Math.ceil(top / step) + 1 }, (_, i) => i * step);
  }
  return [0, top];
}

function Bars({ f }: { f: Extract<FigureData, { kind: "bars" }> }) {
  const low = Math.min(0, ...f.rows.map((r) => r.value)), high = Math.max(0, ...f.rows.map((r) => Math.max(r.value, r.ref ?? 0)));
  const at = (v: number) => ((v - low) / (high - low || 1)) * 100;
  return (
    <div className={low < 0 ? "bars signed" : "bars"}>
      {f.ref && <p className="legend"><i className="tick" /> {f.ref}</p>}
      {f.rows.map((r) => {
        const end = Math.max(at(Math.max(r.value, 0)), r.ref == null ? 0 : at(r.ref));
        return (
          <div className="row" key={r.name} tabIndex={0} aria-label={`${r.name}: ${label(r.value, f.unit)}${r.ref == null ? "" : `, expected ${label(r.ref, f.unit)}`}`}>
            <span className="name">{r.name}</span>
            <span className="plot">
              <i className={r.value < 0 ? "fill less" : "fill"} style={{ left: `${at(Math.min(r.value, 0))}%`, width: `${Math.max(at(Math.max(r.value, 0)) - at(Math.min(r.value, 0)), 0.3)}%` }} />
              {low < 0 && <i className="zero" style={{ left: `${at(0)}%` }} />}
              {r.ref != null && <i className="tick" style={{ left: `${at(r.ref)}%` }} />}
              <b style={r.value < 0 ? { right: `${100 - at(r.value)}%` } : { left: `${end}%` }}>{label(r.value, f.unit)}</b>
            </span>
            {r.ref != null && <span className="tip" role="presentation">{r.name}: {label(r.value, f.unit)}. {f.ref}: {label(r.ref, f.unit)}.</span>}
          </div>);
      })}
    </div>
  );
}

function Lines({ panel, weeks, unit, steps }: { panel: Panel; weeks: string[]; unit: string; steps: number[] }) {
  const [on, setOn] = useState<number | null>(null);
  const W = 460, H = 190, L = 44, R = 54, T = 10, B = 24, n = weeks.length - 1, top = steps[steps.length - 1];
  const x = (i: number) => L + (i / n) * (W - L - R), y = (v: number) => T + (1 - v / top) * (H - T - B);
  const ends = panel.series.map((s, k) => ({ k, at: y(s.values[n]), v: s.values[n] })).sort((a, b) => a.at - b.at);
  if (ends.length === 2 && ends[1].at - ends[0].at < 15) { const m = (ends[0].at + ends[1].at) / 2; ends[0].at = m - 7.5; ends[1].at = m + 7.5; }
  const move = (e: React.PointerEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    setOn(Math.max(0, Math.min(n, Math.round((((e.clientX - box.left) / box.width) * W - L) / (W - L - R) * n))));
  };
  return (
    <div className="panel">
      {panel.name && <h4>{panel.name}</h4>}
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${panel.name || "Line chart"}: ${panel.series.map((s) => `${s.name} from ${label(s.values[0], unit)} to ${label(s.values[n], unit)}`).join(", ")}`} onPointerMove={move} onPointerLeave={() => setOn(null)}>
        {steps.map((t) => <g key={t}><line className="grid" x1={L} x2={W - R} y1={y(t)} y2={y(t)} /><text className="axis" x={L - 7} y={y(t) + 4} textAnchor="end">{t}{unit}</text></g>)}
        {on != null && <line className="cross" x1={x(on)} x2={x(on)} y1={T} y2={H - B} />}
        {panel.series.map((s, k) => <polyline key={s.name} className={`s${k + 1}`} points={s.values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ")} />)}
        {panel.series.map((s, k) => <circle key={s.name} className={`d${k + 1}`} cx={x(on ?? n)} cy={y(s.values[on ?? n])} r="4.5" />)}
        {ends.map((e) => <text key={e.k} className="end" x={W - R + 9} y={e.at + 4.5}>{label(e.v, unit)}</text>)}
        <text className="axis" x={L} y={H - 6}>{month(weeks[0])}</text><text className="axis" x={W - R} y={H - 6} textAnchor="end">{month(weeks[n])}</text>
      </svg>
      <p className="read" aria-live="polite">{on == null ? " " : `Week of ${weeks[on]}: ${panel.series.map((s) => `${s.name} ${label(s.values[on], unit)}`).join(", ")}`}</p>
    </div>
  );
}

export function Figure({ f }: { f: FigureData }) {
  const steps = f.kind === "lines" ? ticks(Math.max(...f.panels.flatMap((p) => p.series.flatMap((s) => s.values)))) : [];
  return (
    <figure className="chart">
      <figcaption><b>{f.title}</b></figcaption>
      {f.kind === "bars" ? <Bars f={f} /> : (
        <>
          {f.panels[0].series.length > 1 && <p className="legend">{f.panels[0].series.map((s, k) => <span key={s.name}><i className={`key s${k + 1}`} /> {s.name}</span>)}</p>}
          <div className={f.panels.length > 1 ? "panels" : ""}>{f.panels.map((p) => <Lines key={p.name} panel={p} weeks={f.weeks} unit={f.unit} steps={steps} />)}</div>
          <details><summary>Show the numbers</summary><div className="scroll"><table>
            <thead><tr><th>Week</th>{f.panels.flatMap((p) => p.series.map((s) => <th key={p.name + s.name}>{p.name ? `${p.name}, ${s.name.toLowerCase()}` : s.name}</th>))}</tr></thead>
            <tbody>{f.weeks.map((w, i) => ({ w, i })).filter(({ i }) => (f.weeks.length - 1 - i) % 13 === 0).map(({ w, i }) => <tr key={w}><td>{w}</td>{f.panels.flatMap((p) => p.series.map((s) => <td key={p.name + s.name}>{label(s.values[i], f.unit)}</td>))}</tr>)}</tbody>
          </table></div></details>
        </>)}
      <p className="note">{f.note}</p>
    </figure>
  );
}
