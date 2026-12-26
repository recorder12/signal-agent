"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { LAYERS } from "@/lib/layers";

export function Tabs() {
  const path = usePathname();
  const on = (href: string) => (path === href ? "page" as const : undefined);
  return (
    <nav className="tabs" aria-label="Layers">
      {LAYERS.map((l) => (
        <Link key={l.n} href={`/layer-${l.n}`} className={`tab l${l.n}`} aria-current={on(`/layer-${l.n}`)}>
          <span>Layer {l.n}</span><small>{l.name}</small>
        </Link>
      ))}
      <Link href="/search" className="find" aria-current={on("/search")} aria-label="Search companies" title="Search companies">
        <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5" /><path d="m15.5 15.5 5.5 5.5" /></svg>
      </Link>
    </nav>
  );
}
