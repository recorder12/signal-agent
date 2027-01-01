import Link from "@/components/Link";

export function Sub({ here }: { here: "papers" | "filings" | "funding" | "hiring" | "patents" }) {
  return (
    <nav className="sub" aria-label="Technology sources">
      <Link href="/layer-1" aria-current={here === "papers" ? "page" : undefined}>Papers</Link>
      <Link href="/layer-1/patents" aria-current={here === "patents" ? "page" : undefined}>Patents</Link>
      <Link href="/layer-1/filings" aria-current={here === "filings" ? "page" : undefined}>Company filings</Link>
      <Link href="/layer-1/funding" aria-current={here === "funding" ? "page" : undefined}>Funding</Link>
      <Link href="/layer-1/hiring" aria-current={here === "hiring" ? "page" : undefined}>Hiring</Link>
    </nav>
  );
}
