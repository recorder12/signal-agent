"use client";
import Link from "@/components/Link";
import { usePathname } from "next/navigation";
import { inside } from "@/lib/base";
import { useEffect, useState } from "react";

/** The way to the Admin page and out again, on every page, for the signed-in owner only. */
export function Account() {
  const path = inside(usePathname());
  const [mine, setMine] = useState(false);
  const [busy, setBusy] = useState(false);
  const [trouble, setTrouble] = useState(false);
  useEffect(() => {
    // Visitors have no hint, so the site is not asked for them outside the page with the sign-in.
    if (mine || !(/(^|; )signal-owner=1/.test(document.cookie) || path === "/admin")) return;
    let here = true;
    fetch("/api/memos/me", { cache: "no-store" }).then((r) => r.json()).then((m) => { if (here) setMine(Boolean(m.in)); }, () => {});
    return () => { here = false; };
  }, [path, mine]);
  if (!mine) return null;
  const out = async () => {
    setBusy(true); setTrouble(false);
    const r = await fetch("/api/admin/logout", { method: "POST" }).catch(() => null);
    // A full load also drops what the browser still holds of the private pages.
    if (r?.ok) window.location.reload(); else { setTrouble(true); setBusy(false); }
  };
  return <div className="account">{trouble && <span className="down" role="alert">Not signed out. Try again.</span>}<Link href="/admin" aria-current={path === "/admin" ? "page" : undefined}>Admin</Link><button type="button" disabled={busy} onClick={out}>{busy ? "Signing out" : "Sign out"}</button></div>;
}
