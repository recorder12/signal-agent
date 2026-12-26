import { pct, type Sector } from "@/lib/layer3";

/** All applications (filled) against likely employers (open), change from a year earlier. */
export function GapChart({ rows }: { rows: Sector[] }) {
  const data = rows.filter((r) => r.yoy_3m != null && r.employer_yoy_3m != null)
    .sort((a, b) => b.yoy_3m! - a.yoy_3m!);
  const all = data.flatMap((r) => [r.yoy_3m!, r.employer_yoy_3m!]);
  const lo = Math.floor(Math.min(0, ...all) / 20) * 20, hi = Math.ceil(Math.max(0, ...all) / 20) * 20;
  const x = (v: number) => 236 + ((v - lo) / (hi - lo)) * 500;
  const step = 30, h = data.length * step + 44;
  const ticks = Array.from({ length: (hi - lo) / 20 + 1 }, (_, i) => lo + i * 20);
  return (
    <div className="scroll">
      <svg viewBox={`0 0 760 ${h}`} className="gap" role="img" aria-label="Change in all applications and likely-employer applications by sector">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={26} y2={h - 8} className={t === 0 ? "zero" : "grid"} />
            <text x={x(t)} y={16} textAnchor="middle" className="tick">{pct(t).replace(".0", "")}</text>
          </g>
        ))}
        {data.map((r, i) => {
          const y = 44 + i * step;
          return (
            <g key={r.code} className={r.diverging ? "row split" : "row"}>
              <text x={222} y={y + 4} textAnchor="end">{r.name.replace("Professional, Scientific & Technical", "Professional & Technical")}</text>
              <line x1={x(r.yoy_3m!)} x2={x(r.employer_yoy_3m!)} y1={y} y2={y} className="link" />
              <circle cx={x(r.employer_yoy_3m!)} cy={y} r={5} className="open"><title>{`${r.name}, likely employers: ${pct(r.employer_yoy_3m)}`}</title></circle>
              <circle cx={x(r.yoy_3m!)} cy={y} r={5.5} className="dot"><title>{`${r.name}, all applications: ${pct(r.yoy_3m)}`}</title></circle>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
