"use client";
import Link from "@/components/Link";
import { usePathname } from "next/navigation";
import { inside } from "@/lib/base";
import { LAYERS } from "@/lib/layers";

const REST = [["/picks", "AI’s Picks"], ["/memos", "Memos"], ["/search", "Companies"], ["/reports", "Reports"], ["/supervisor", "Supervisor"], ["/how-it-works", "How it works"]] as const;

export function Tabs() {
  const path = inside(usePathname());
  const on = (href: string) => (path === href || (href === "/memos" && path.startsWith("/memo/")) ? "page" as const : path.startsWith(`${href}/`) ? "true" as const : undefined);
  return (
    <nav className="tabs" aria-label="Main">
      <Link href="/" aria-current={path === "/" ? "page" : undefined}>Overview</Link>
      {LAYERS.map((l) => <Link key={l.n} href={`/layer-${l.n}`} aria-current={on(`/layer-${l.n}`)} title={`Layer ${l.n}`}><i>{l.n}</i>{l.name}</Link>)}
      {REST.map(([href, name], i) => <Link key={href} href={href} className={i ? undefined : "push"} aria-current={on(href)}>{name}</Link>)}
    </nav>
  );
}
