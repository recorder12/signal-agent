"use client";
import { usePathname, useRouter } from "next/navigation";
import { inside, to } from "@/lib/base";
import { useEffect, useRef, useState } from "react";
import { Cells } from "@/components/Layers";
import { asFound, matches, near, without, wordsOf, type Found } from "@/lib/find";
import type { Startup } from "@/lib/startup";

const SHOWN = 7;

/** The search box in the header of every page. On the company page it filters the list itself. */
export function Finder({ count }: { count: number }) {
  const router = useRouter(), here = inside(usePathname()) === "/search";
  const [text, setText] = useState("");
  const [list, setList] = useState<Found[] | null>(null);
  const [open, setOpen] = useState(false);
  const [at, setAt] = useState(-1);
  const box = useRef<HTMLInputElement>(null);

  useEffect(() => {
    // A link such as /search?q=memory fills the box. Leaving the page empties it.
    setText(here ? new URLSearchParams(window.location.search).get("q") ?? "" : "");
    setOpen(false);
  }, [here]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (e.key === "/" && !e.metaKey && !e.ctrlKey && !["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName)) { e.preventDefault(); box.current?.focus(); }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);

  const load = () => { if (!list) Promise.all(["/companies.json", "/startups.json"].map((u) => fetch(u).then((r) => r.json()))).then((r) => { const c = r[0] as Found[], s = r[1] as Startup[]; setList([...without(c, s), ...s.map(asFound)]); }).catch(() => setList(null)); };
  const words = wordsOf(text);
  const found = words.length && list ? list.filter((c) => matches(c.all, words)).map((c, i) => ({ c, i })).sort((a, b) => near(b.c, text) - near(a.c, text) || a.i - b.i).map(({ c }) => c) : [];
  const first = found.slice(0, SHOWN), show = open && !here && words.length > 0 && list != null;
  const put = (q: string) => window.history.replaceState(null, "", q.trim() ? `/search?q=${encodeURIComponent(q.trim())}` : "/search");
  // A researched startup has a page of its own.
  const pick = (c: Found) => { if (!c.page) return go(c.name); setOpen(false); box.current?.blur(); router.push(to(c.page)); };
  const go = (q: string) => { setText(q); setOpen(false); box.current?.blur(); if (here) put(q); else router.push(to(q.trim() ? `/search?q=${encodeURIComponent(q.trim())}` : "/search")); };

  return (
    <form role="search" className="finder" onSubmit={(e) => { e.preventDefault(); if (show && at >= 0 && first[at]) pick(first[at]); else go(text); }}
      onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}>
      <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5" /><path d="m15.5 15.5 5.5 5.5" /></svg>
      <input ref={box} type="search" value={text} autoComplete="off" placeholder={`Search ${count.toLocaleString("en-US")} companies: robotics, battery, NVDA`} aria-label="Search companies by name, ticker or subject"
        role="combobox" aria-expanded={show} aria-controls="found" aria-autocomplete="list" aria-activedescendant={show && at >= 0 ? `found-${at}` : undefined}
        onFocus={() => { load(); setOpen(true); }}
        onChange={(e) => { setText(e.target.value); setAt(-1); setOpen(true); load(); if (here) put(e.target.value); }}
        onKeyDown={(e) => {
          if (e.key === "Escape") setOpen(false);
          if (!show || (e.key !== "ArrowDown" && e.key !== "ArrowUp")) return;
          e.preventDefault();
          setAt((x) => (e.key === "ArrowDown" ? Math.min(x + 1, first.length - 1) : Math.max(x - 1, -1)));
        }} />
      <button type="submit">Search</button>
      {show && <div className="found">
        <ul id="found" role="listbox" aria-label="Companies">{first.map((c, i) => (
          <li key={c.id} id={`found-${i}`} role="option" aria-selected={i === at} onMouseDown={(e) => { e.preventDefault(); pick(c); }} onMouseEnter={() => setAt(i)}>
            <b>{c.name}</b><span className="tick">{c.ticker}</span><span className="does">{c.does}</span><Cells on={c.layers} />
          </li>))}</ul>
        {found.length ? <button type="submit" className="allof" onMouseDown={(e) => { e.preventDefault(); go(text); }}>{found.length > SHOWN ? `See all ${found.length.toLocaleString("en-US")} companies` : "See them in the list"}</button> : <p>No company fits “{text.trim()}”. Try a shorter word.</p>}
      </div>}
    </form>
  );
}
