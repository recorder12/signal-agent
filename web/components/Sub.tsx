import Link from "next/link";

export function Sub({ here }: { here: "papers" | "filings" }) {
  return (
    <nav className="sub" aria-label="Technology sources">
      <Link href="/layer-1" aria-current={here === "papers" ? "page" : undefined}>Papers</Link>
      <Link href="/layer-1/filings" aria-current={here === "filings" ? "page" : undefined}>Company filings</Link>
    </nav>
  );
}
