import type { Metadata, Viewport } from "next";
import Link from "next/link";
import "@fontsource-variable/sofia-sans-semi-condensed";
import { Finder } from "@/components/Finder";
import { Tabs } from "@/components/Tabs";
import { companies } from "@/lib/companies";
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
          <Finder count={companies?.companies.length ?? 0} />
          <Tabs />
        </header>
        <main>{children}</main>
        <footer><span>Built by Byeonggeon Kim. Research tool, not investment advice.</span><Link href="/activity">All activity</Link><Link href="/trust">How it checks itself</Link><Link href="/guide">How to read the sources</Link><Link href="/admin" prefetch={false}>Admin</Link></footer>
      </body>
    </html>
  );
}
