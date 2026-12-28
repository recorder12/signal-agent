import { Meaning } from "@/components/Meaning";
import { When } from "@/components/Guide";
import { Industries, Raises } from "@/components/FundingView";
import { Sub } from "@/components/Sub";
import { Warning } from "@/components/Warning";
import { funding } from "@/lib/funding";
import { day } from "@/lib/layer3";

export const metadata = { title: "Funding" };

export default function Page() {
  const f = funding;
  return (
    <>
      <Sub here="funding" />
      <Warning agents={["Funding"]} />
      <section className="lead">
        <h1>Funding</h1>
        <Meaning id="funding" />
        {f ? <p className="note">{f.sources.raises.status === "ok" ? "Up to date" : "Source error, showing last good data"}, checked {day(f.sources.raises.checked_at)}. Statistics run through {f.through}.{f.collected.left > 0 && ` ${f.collected.left} days are still being read.`}</p>
          : <p><b>Not running yet.</b> The first list appears after the first run.</p>}
        <When id="funding"><p>Every private raise reported to the SEC on Form D is counted by code. Some startups never file one, or file late. What a company does comes from a web search by Claude, not from the form, and only one model looked. This is not investment advice.</p></When>
      </section>
      {f && <Raises rows={f.highlights!} />}
      {f && <Industries rows={f.industries!} />}
    </>
  );
}
