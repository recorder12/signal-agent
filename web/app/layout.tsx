import type { Metadata } from "next";
import Link from "next/link";
import { Tabs } from "@/components/Tabs";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Signal Agent", template: "%s · Signal Agent" },
  description: "Tracks where technology and markets are changing, and shows the evidence.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="top">
          <Link href="/" className="brand">Signal Agent</Link>
          <Link href="/reports">Weekly reports</Link><Link href="/supervisor">Supervisor</Link><Link href="/trust">How it checks itself</Link>
        </header>
        <div className="board"><Tabs /><main>{children}</main></div>
        <footer>Built by Byeonggeon Kim. Research tool, not investment advice.</footer>
      </body>
    </html>
  );
}
