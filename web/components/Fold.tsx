import type { ReactNode } from "react";

/** Explanations stay on the page, but closed. The numbers come first. */
export function Fold({ title, side, open, children }: { title: string; side?: ReactNode; open?: boolean; children: ReactNode }) {
  return <details className="fold" open={open}><summary><h2>{title}</h2>{side && <span className="side">{side}</span>}</summary><div className="inside">{children}</div></details>;
}
