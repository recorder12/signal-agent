import type { Metadata, Viewport } from "next";
import { Desk } from "@/components/Desk";
import { SignIn } from "@/components/SignIn";
import usage from "@/data/usage.json";
import { missing, setup, signedIn } from "@/lib/admin";
import { companies } from "@/lib/companies";
import { profiles, startups } from "@/lib/startups";

export const metadata: Metadata = { title: "Admin", robots: { index: false, follow: false } };
export const viewport: Viewport = { themeColor: "#3a2577", colorScheme: "light" };
export const dynamic = "force-dynamic";

export default async function Page() {
  const left = setup();
  if (missing().length) return (
    <section className="lead admin"><h1>Admin</h1><p>This page is for the owner, and it is not set up yet. These settings of the project on Vercel need a change, and then a new deployment:</p><ul>{left.map((x) => <li key={x}>{x}</li>)}</ul></section>);
  if (!(await signedIn())) return <section className="lead admin"><h1>Admin</h1><p>This page is for the owner. Everything else on this site is open to everyone.</p><SignIn /></section>;
  return <>{left.map((x) => <p key={x} className="warning">{x}</p>)}<Desk usage={usage} followed={startups?.followed ?? []} slots={startups?.slots ?? 0} names={profiles.map((p) => p.name).sort((a, b) => a.localeCompare(b))} companies={(companies?.companies ?? []).map((c) => ({ name: c.name, ticker: c.ticker }))} /></>;
}
