import Link from "@/components/Link";
import activity from "@/data/activity.json";

const when = (iso: string) => new Date(iso).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: "America/New_York" });

/** What the agents did. The short form leaves out the details. */
export function Log({ only }: { only?: number }) {
  return (
    <ol className={only ? "log brief" : "log"}>{activity.slice(0, only).map((e, i) => {
      const [href, who] = e.layer ? [`/layer-${e.layer}`, `Layer ${e.layer}`] : e.agent === "Companies" ? ["/search", "Companies"] : e.agent === "AI's Picks" ? ["/picks", "AI’s Picks"] : e.agent === "Startups" ? ["/memos", "Startups"] : ["/reports", "Report"];
      return <li key={`${e.at}-${i}`} className={e.kind}><time dateTime={e.at}>{when(e.at)}</time><Link href={href}>{who}</Link>
        <div>{e.title}{!only && "retired" in e && <p>From the first version of Layer 1, which has been replaced.</p>}{!only && e.detail && <p>{e.detail}</p>}</div></li>;
    })}</ol>
  );
}
