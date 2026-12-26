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
        <p>Every US patent application, counted on the Thursday it is published. That is usually about 18 months after it was filed, so this shows what companies worked on then.</p>
        {p ? <p className="note">{p.sources.patents.status === "ok" ? "Up to date" : "Source error, showing last good data"}, checked {day(p.sources.patents.checked_at)}. Applications published through {p.through}. {p.note}</p>
          : <p><b>Not running yet.</b> Three years of applications are counted first.</p>}
      </section>
      {classes.length > 0 && <section><h2>Look inside a class</h2><p className="chips">{classes.map((f) => <Link key={f.code} href={`/layer-1/patents/${f.code}`}>{f.name}</Link>)}</p></section>}
      {p && <Trends categories={p.categories!} keywords={p.keywords!} fields={classes.map((f) => f.code)} words={words} />}
      {p?.companies && <Companies rows={p.companies} />}
      {p && <section><p className="note">Source: <a href="https://data.uspto.gov">USPTO Open Data Portal</a>. An application is a request, not a granted patent.</p></section>}
    </>
  );
}
