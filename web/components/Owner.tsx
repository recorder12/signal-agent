"use client";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { SignIn } from "@/components/SignIn";
import type { Asked, Listed } from "@/lib/memo";
import { shortDate } from "@/lib/startup";

const STANCE: Record<string, string> = { invest: "Invest", watch: "Watch", pass: "Pass" };
async function call<T>(path: string, body?: unknown): Promise<T> {
  const r = await fetch(path, body === undefined ? undefined : { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }).catch(() => null);
  const data = await r?.json().catch(() => null);
  if (!r?.ok) throw new Error(data?.error ?? "The site did not answer. Try again.");
  return data as T;
}

/** What only the owner sees: his memos, and buttons to write one or to follow a company. Visitors see nothing, or a small sign-in. */
export function Owner({ company, followed, names }: { company?: { id: string; name: string }; followed?: boolean; names?: { id: string; name: string }[] }) {
  const [me, setMe] = useState<{ set: boolean; in: boolean } | null>(null);
  const [data, setData] = useState<{ memos: Listed[]; asked: Asked[] } | null>(null);
  const [name, setName] = useState("");
  const [note, setNote] = useState<{ good: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const alive = useRef(true);
  const load = useCallback(() => call<{ memos: Listed[]; asked: Asked[] }>("/api/memos").then(setData, (e) => setNote({ good: false, text: e.message })), []);
  useEffect(() => { alive.current = true; call<{ set: boolean; in: boolean }>("/api/memos/me").then((m) => { setMe(m); if (m.in) load(); }, () => {}); return () => { alive.current = false; }; }, [load]);
  const writing = data?.asked.find((a) => a.status === "writing" && Date.now() - Date.parse(a.at) < 45 * 60_000);
  useEffect(() => { if (!writing) return; const t = setInterval(load, 8000); return () => clearInterval(t); }, [writing, load]);
  if (!me?.set) return null;
  if (!me.in) return <section className="noprint"><details className="when"><summary><u>Owner sign in</u></summary><SignIn /></details></section>;

  /** Starts a run on GitHub and follows it. The run of a memo writes its own state into the database. */
  const go = async (path: string, body: { action: string; company: string }, done: string) => {
    setBusy(true); setNote({ good: true, text: "Sent to GitHub. It starts in a few seconds." });
    try {
      const { request, workflow } = await call<{ request: string; workflow: string }>(path, body);
      for (let i = 0; i < 160 && alive.current; i++) {
        await new Promise((r) => setTimeout(r, 5000));
        const now = await call<{ status: string; result?: { ok: boolean } }>(`/api/admin/request?id=${request}&workflow=${workflow}`).catch(() => null);
        if (body.action === "write") { const d = await call<{ memos: Listed[]; asked: Asked[] }>("/api/memos").catch(() => null); if (d) setData(d); if (d?.asked.some((a) => a.request === request && a.status !== "writing")) break; if (d?.asked.some((a) => a.request === request)) { setNote(null); setBusy(false); } }
        if (now?.status === "ended") { setNote({ good: Boolean(now.result?.ok), text: now.result?.ok ? done : "GitHub could not do this. Open the runs of the repository to see why." }); break; }
      }
      await load();
    } catch (e) { setNote({ good: false, text: (e as Error).message }); }
    setBusy(false);
  };
  const mine = (data?.memos ?? []).filter((m) => !company || m.company === company.id), failed = data?.asked.find((a) => a.status === "failed" && Date.now() - Date.parse(a.at) < 86_400_000 && (!company || a.asked === company.id));
  return (
    <section className="owner noprint"><div className="head"><h2>{company ? "Your memos on this company" : "Your memos"}</h2><p className="note">Only you see this part</p></div>
      {mine.length > 0 ? <ul className="reports">{mine.map((m) => <li key={m.id}><Link href={`/memo/${m.id}`}>{m.name}, {shortDate(m.at.slice(0, 10))}</Link><span>Claude: <b className={`tag s-${m.stances[0]}`}>{STANCE[m.stances[0]]}</b> Gemini: <b className={`tag s-${m.stances[1]}`}>{STANCE[m.stances[1]]}</b> {m.public ? "Everyone can read it" : "Private"}
        <button type="button" className="link" disabled={busy} onClick={() => go("/api/memos", { action: m.public ? "withdraw" : "publish", company: m.id }, m.public ? "It leaves the site in about a minute." : "Everyone can read it in about a minute.")}>{m.public ? "Make it private again" : "Show it to everyone"}</button></span></li>)}</ul> : data && <p>No memo yet.</p>}
      {writing && <p role="status">Writing a memo{company ? "" : ` on ${writing.asked}`}: {writing.message.toLowerCase()}. This takes about ten minutes, and you can leave the page.</p>}
      {failed && !writing && <p className="down">The last memo was not written. {failed.message}</p>}
      <form className="row-of" onSubmit={(e) => { e.preventDefault(); go("/api/memos", { action: "write", company: company?.id ?? name }, "The memo is written."); }}>
        {!company && <><label className="wide">Company, or “Name | https://website” for one that is not in the search<input list="all-startups" value={name} required onChange={(e) => setName(e.target.value)} /></label><datalist id="all-startups">{names?.map((n) => <option key={n.id} value={n.name} />)}</datalist></>}
        <button className="more main" disabled={busy || Boolean(writing) || (!company && !name.trim())}>Write a memo</button>
        {company ? <button type="button" className="more" disabled={busy} onClick={() => go("/api/memos/follow", { action: followed ? "stop" : "follow", company: company.name }, followed ? "The agent stops with its next run, which has started." : "The agent follows it from its next run, which has started.")}>{followed ? "Stop following" : "Follow every week"}</button>
          : <button type="button" className="more" disabled={busy || !name.trim()} onClick={() => go("/api/memos/follow", { action: "follow", company: name }, "The agent researches it now and follows it every week.")}>Follow every week</button>}
      </form>
      {note && <p role="status" className={note.good ? "note" : "down"}>{note.text}</p>}
      <p className="note">A memo costs less than $1 of the month’s budget.</p>
    </section>);
}
