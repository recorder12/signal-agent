import type { ReactNode } from "react";

export type Tile = { label: string; value: ReactNode; small?: ReactNode; tone?: string } | false | null | undefined;
/** The few numbers that a page is about. The first one is the largest. */
export function Tiles({ rows }: { rows: Tile[] }) {
  return <dl className="tiles">{rows.filter((r) => !!r).map((r, i) => <div key={r.label} className={i ? undefined : "main"}><dt>{r.label}</dt><dd className={r.tone}>{r.value}</dd>{r.small && <small>{r.small}</small>}</div>)}</dl>;
}
