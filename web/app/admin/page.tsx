import type { Metadata } from "next";
import { Desk } from "@/components/Desk";
import { SignIn } from "@/components/SignIn";
import usage from "@/data/usage.json";
import { missing, signedIn } from "@/lib/admin";
import { companies } from "@/lib/companies";

export const metadata: Metadata = { title: "Admin", robots: { index: false, follow: false } };
export const dynamic = "force-dynamic";

export default async function Page() {
  const left = missing();
  if (left.length) return (
    <section className="lead"><h1>Admin</h1><p>This page is for the owner, and it is not set up yet. Save in the settings of the project on Vercel, for Production: {left.join(" and ")}.</p></section>);
  if (!(await signedIn())) return <section className="lead"><h1>Admin</h1><p>This page is for the owner. Everything else on this site is open to everyone.</p><SignIn /></section>;
  return <Desk usage={usage} companies={(companies?.companies ?? []).map((c) => ({ name: c.name, ticker: c.ticker }))} />;
}
