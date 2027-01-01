import Link from "@/components/Link";
import type { ReactNode } from "react";
import rows from "@/lib/guide.json";

/** How old the news is stays in sight. What it shows and does not show opens. */
export function When({ id, children }: { id: string; children?: ReactNode }) {
  const g = rows.find((r) => r.id === id)!;
  return <details className="when"><summary>From {g.when.toLowerCase().replace(/\.$/, "")}. <u>About this data</u></summary><p>{g.shows} {g.limit} <Link href="/guide">Compare the sources</Link></p>{children}</details>;
}

export function GuideTable() {
  return (
    <div className="scroll"><table className="guide">
      <thead><tr><th>Source</th><th>When it is from</th><th>What it shows</th><th>What it does not show</th></tr></thead>
      <tbody>{rows.map((g) => <tr key={g.id}><td><b>{g.name}</b></td><td>{g.when}</td><td>{g.shows}</td><td>{g.limit}</td></tr>)}</tbody>
    </table></div>
  );
}
