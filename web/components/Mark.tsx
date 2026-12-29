import { KINDS, siteOf } from "@/lib/startup";
import type { ReactNode } from "react";

const HOT = /(\$\s?\d[\d,.]*\s?(?:million|billion|thousand|[MBK]\b)?|[+\-−]?\b\d[\d,.]*\s?(?:%|percent|MW|GW|kW|million|billion)(?!\w))/g;
/** Amounts and shares stand out in running text, so the eye finds them first. */
export function Hot({ children }: { children: string }): ReactNode { return children.split(HOT).map((x, i) => (i % 2 ? <mark key={i}>{x}</mark> : x)); }

/** The kind of an event, always as a word. The color only groups. */
export function Kind({ k }: { k: string }) { return <span className={`tag k-${k}`}>{KINDS[k] ?? "News"}</span>; }

/** The page that proves a line. A page that refused the program is marked, so nobody takes it for checked. */
export function Src({ p }: { p: { url: string; state: "seen" | "closed" } }) {
  return <span className={`src ${p.state}`}><a href={p.url} title={p.state === "seen" ? "The program found the words on this page." : "The program could not open this page, so its words were not checked."}>{siteOf(p.url)}</a>{p.state === "closed" && " not checked"}</span>;
}
