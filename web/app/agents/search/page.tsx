import { Suspense } from "react";
import { Fold } from "@/components/Fold";
import { CompanySearch } from "@/components/CompanySearch";
import { Warning } from "@/components/Warning";
import { companies } from "@/lib/companies";
import { day } from "@/lib/layer3";

export const metadata = { title: "Companies" };

export default function Page() {
  return (
    <>
      <Warning agents={["Companies", "Startups"]} />
      <section className="lead">
        <h1>Companies</h1>
        <p>Young private companies first, then the firms that a layer names. Type a name, ticker or subject in the search box above.</p>
        {companies ? <p className="note">Updated {day(companies.run_at)}, from the last half year. A list to look into, not advice to invest.</p> : <p><b>Not running yet.</b> The first list appears after the first run.</p>}
      </section>
      {companies && <Suspense fallback={<section><p>Loading the list.</p></section>}><CompanySearch companies={companies.companies} /></Suspense>}
      <Fold title="How companies get here"><p><b>Startups</b> come from three public lists: raises told to the SEC, the Y Combinator directory, and US research grants. They are at most six years old and raised $0.5 to $40 million in two years. More signs come first, and the newest raise next. A word such as “Seed” stands there only if a page names the round.</p><p><b>Other firms</b> are here because a layer names them. A firm can be here because it files patents, raises money, makes something that is short, or cannot get it. Companies named by more layers come first.</p><ul>
        <li><b>Layer 1:</b> an important SEC filing, an unusual raise, fast growing patent applications, or many applications on a rising keyword.</li>
        <li><b>Layer 2:</b> it makes or leads a topic that expert communities talk about more. An AI finds the maker, with a page that says so.</li>
        <li><b>Layer 3:</b> it was incorporated in the last two years and already raises an unusual amount. Counts of new businesses have no names, so few companies come from here.</li>
        <li><b>Layer 4:</b> its filing reports a shortage, or it makes what is short.</li>
      </ul><p className="note">Companies appear by themselves and are marked “Not reviewed yet” until the owner has looked at them. The owner can hide a company.</p></Fold>
    </>
  );
}
