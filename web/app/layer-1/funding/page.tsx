import { Meaning } from "@/components/Meaning";
import { When } from "@/components/Guide";
import { Industries, Raises } from "@/components/FundingView";
import { Sub } from "@/components/Sub";
import { Warning } from "@/components/Warning";
import { funding } from "@/lib/funding";
import { Tiles } from "@/components/Tiles";
import { num, pct, tone } from "@/lib/format";
import { dollars } from "@/lib/startup";
import { day } from "@/lib/layer3";

export const metadata = { title: "Funding" };

export default function Page() {
  const f = funding, all = f?.industries?.find((i) => i.name === "All companies")?.periods.quarter, big = [...(f?.highlights ?? [])].sort((a, b) => b.sold - a.sold)[0];
  return (
    <>
      <Sub here="funding" />
      <Warning agents={["Funding"]} />
      <section className="lead">
        <h1>Funding</h1>
        <Meaning id="funding" />
        {all && f && <Tiles rows={[big && { label: "Largest unusual raise, 45 days", value: dollars(big.sold), small: big.name }, { label: "Raises, 13 weeks", value: num(all.count.now), small: <span className={tone(all.count.change)}>{pct(all.count.change)}</span> }, { label: "Money raised, 13 weeks", value: dollars(all.dollars.now), small: <span className={tone(all.dollars.change)}>{pct(all.dollars.change)}</span> }, { label: "Unusual raises", value: f.highlights!.length }]} />}
        {f ? <p className="note">{f.sources.raises.status === "ok" ? "Up to date" : "Source error, showing last good data"}, checked {day(f.sources.raises.checked_at)}. Statistics run through {f.through}.{f.collected.left > 0 && ` ${f.collected.left} days are still being read.`}</p>
          : <p><b>Not running yet.</b> The first list appears after the first run.</p>}
        <When id="funding"><p>Every private raise reported to the SEC on Form D is counted by code. Some startups never file one, or file late. What a company does comes from a web search by Claude, not from the form, and only one model looked. This is not investment advice.</p></When>
      </section>
      {f && <Raises rows={f.highlights!} />}
      {f && <Industries rows={f.industries!} />}
    </>
  );
}
