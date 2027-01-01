import type { Metadata, Viewport } from "next";
import NextLink from "next/link";
import Link from "@/components/Link";
import "@fontsource-variable/sofia-sans";
import "@fontsource-variable/sofia-sans-semi-condensed";
import { Account } from "@/components/Account";
import { Arrive } from "@/components/Arrive";
import { Finder } from "@/components/Finder";
import { Tabs } from "@/components/Tabs";
import { companies } from "@/lib/companies";
import { without } from "@/lib/find";
import { startups } from "@/lib/startups";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Signal Agent", template: "%s · Signal Agent" },
  description: "Tracks where technology and markets are changing, and shows the evidence.",
};
export const viewport: Viewport = { themeColor: "#0d1f26", colorScheme: "dark" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="top">
          <Link href="/" className="brand">Signal Agent</Link>
          <Finder count={without(companies?.companies ?? [], startups?.companies ?? []).length + (startups?.count.companies ?? 0)} />
          <Account />
          <Tabs />
        </header>
        <main>{children}</main>
        <Arrive />
        <footer><span>Built by <NextLink href="/">Byeonggeon Kim</NextLink>. Research tool, not investment advice.</span><Link href="/activity">All activity</Link><Link href="/trust">How it checks itself</Link><Link href="/guide">How to read the sources</Link><Link href="/admin" rel="nofollow">Admin</Link></footer>
      </body>
    </html>
  );
}
