import type { Metadata } from "next";
import Link from "next/link";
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
          <nav aria-label="Main">
            <Link href="/">Overview</Link>
            <Link href="/layer-c">Formation</Link>
            <Link href="/trust">How it checks itself</Link>
          </nav>
        </header>
        <main>{children}</main>
        <footer>Built by Byeonggeon Kim. Research tool, not investment advice.</footer>
      </body>
    </html>
  );
}
