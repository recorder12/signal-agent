import { Meaning } from "@/components/Meaning";
import { Fold } from "@/components/Fold";
import { When } from "@/components/Guide";
import Link from "next/link";
import { Companies } from "@/components/Companies";
import { Sub } from "@/components/Sub";
import { Trends } from "@/components/Trends";
import { Warning } from "@/components/Warning";
import { day } from "@/lib/layer3";
import { classes, patents, words } from "@/lib/patents";

export const metadata = { title: "Patents" };

export default function Page() {
  const p = patents;
  return (
    <>
      <Sub here="patents" />
      <Warning agents={["Patents"]} />
      <section className="lead">
        <h1>Patents</h1>
        <Meaning id="patents" />
        {p ? <p className="note">{p.sources.patents.status === "ok" ? "Up to date" : "Source error, showing last good data"}, checked {day(p.sources.patents.checked_at)}. Applications published through {p.through}.</p>
          : <p><b>Not running yet.</b> Three years of applications are counted first.</p>}
        <When id="patents"><p>Applications are counted on the Thursday they are published. {p?.note}</p></When>
      </section>
      {classes.length > 0 && <Fold title="Look inside a class" side={`${classes.length} classes`}><p className="chips">{classes.map((f) => <Link key={f.code} href={`/layer-1/patents/${f.code}`}>{f.name}</Link>)}</p></Fold>}
      {p && <Trends categories={p.categories!} keywords={p.keywords!} fields={classes.map((f) => f.code)} words={words} />}
      {p?.companies && <Companies rows={p.companies} />}
      {p && <section><p className="note">Source: <a href="https://data.uspto.gov">USPTO Open Data Portal</a>. An application is a request, not a granted patent.</p></section>}
    </>
  );
}
