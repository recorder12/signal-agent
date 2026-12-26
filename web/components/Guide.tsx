import Link from "next/link";
import rows from "@/lib/guide.json";

/** One line on each source page: how old the news is. */
export function When({ id }: { id: string }) {
  const g = rows.find((r) => r.id === id)!;
  return <p className="when"><b>When this is from: {g.when.toLowerCase()}.</b> {g.shows} {g.limit} <Link href="/guide">Compare the sources</Link></p>;
}

export function GuideTable() {
  return (
    <div className="scroll"><table className="guide">
      <thead><tr><th>Source</th><th>When it is from</th><th>What it shows</th><th>What it does not show</th></tr></thead>
      <tbody>{rows.map((g) => <tr key={g.id}><td><b>{g.name}</b></td><td>{g.when}</td><td>{g.shows}</td><td>{g.limit}</td></tr>)}</tbody>
    </table></div>
  );
}
