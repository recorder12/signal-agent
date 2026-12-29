"use client";
import { usePathname } from "next/navigation";
import { useEffect } from "react";

/** Somebody who comes for one row finds it open, in sight and marked. The browser does none of this for a closed row. */
export function Arrive() {
  const path = usePathname();
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const go = (tries = 0) => {
      let id = "";
      try { id = decodeURIComponent(window.location.hash.slice(1)); } catch { /* not an address */ }
      if (!id) return;
      const el = document.getElementById(id);
      // A long list may still have to show the row.
      if (!el) { if (tries < 15) timer = setTimeout(() => go(tries + 1), 100); return; }
      for (let x: HTMLElement | null = el; x; x = x.parentElement) if (x instanceof HTMLDetailsElement) x.open = true;
      document.querySelectorAll(".arrived").forEach((x) => x.classList.remove("arrived"));
      if (el.matches("tr,details")) el.classList.add("arrived");
      timer = setTimeout(() => el.scrollIntoView({ block: el.matches("tr") ? "center" : "start" }), 60);
    };
    const again = () => go();
    timer = setTimeout(go, 60);
    window.addEventListener("hashchange", again);
    return () => { clearTimeout(timer); window.removeEventListener("hashchange", again); };
  }, [path]);
  return null;
}
