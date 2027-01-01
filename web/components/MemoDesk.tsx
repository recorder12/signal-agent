"use client";
import Link from "@/components/Link";
import { useCallback, useEffect, useRef, useState } from "react";
import type { Asked, Listed } from "@/lib/memo";
import { shortDate } from "@/lib/startup";

type Box = { memos: Listed[]; asked: Asked[] };
type Note = { good: boolean; text: string } | null;
export type Followed = { id: string; name: string; since: string; by: string; page: boolean };
const STANCE: Record<string, string> = { invest: "Invest", watch: "Watch", pass: "Pass" };
const LONG = 45 * 60_000;

async function call<T>(path: string, body?: unknown): Promise<T> {
  const r = await fetch(path, body === undefined ? undefined : { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }).catch(() => null);
  if (r?.status === 401) window.location.reload();
  const data = await r?.json().catch(() => null);
  if (!r?.ok) throw new Error(data?.error ?? "The site did not answer. Try again.");
  return data as T;
}

/** Starts a run on GitHub and follows it until it has ended. `look` runs at every step and may end the wait early. */
function useRun() {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note>(null);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  const go = useCallback(async (path: string, body: { action: string; company: string }, done: string, look?: (request: string) => Promise<boolean>) => {
    let good = false;
    setBusy(true); setNote({ good: true, text: "Sent to GitHub. It starts in a few seconds." });
    try {
      const { request, workflow } = await call<{ request: string; workflow: string }>(path, body);
      for (let i = 0; i < 160 && alive.current; i++) {
        await new Promise((r) => setTimeout(r, 5000));
        if (await look?.(request)) { good = true; setNote(null); break; }
        const now = await call<{ status: string; result?: { ok: boolean } }>(`/api/admin/request?id=${request}&workflow=${workflow}`).catch(() => null);
        if (now?.status === "ended") { good = Boolean(now.result?.ok); setNote({ good, text: good ? done : "GitHub could not do this. Open the runs of the repository to see why." }); break; }
      }
    } catch (e) { setNote({ good: false, text: (e as Error).message }); }
    if (alive.current) setBusy(false);
    return good;
  }, []);
  return { busy, note, go };
}
const Told = ({ note }: { note: Note }) => note && <p role="status" className={note.good ? "note" : "down"}>{note.text}</p>;

/** All memos, private and public, and the form that starts a new one. */
export function Memos({ names }: { names: string[] }) {
  const [data, setData] = useState<Box | null>(null);
  const [trouble, setTrouble] = useState("");
  const [name, setName] = useState("");
  const { busy, note, go } = useRun();
  const load = useCallback(() => call<Box>("/api/memos").then((d) => { setData(d); setTrouble(""); return d; }, (e) => { setTrouble(e.message); return null; }), []);
  useEffect(() => { load(); }, [load]);
  const writing = data?.asked.find((a) => a.status === "writing" && Date.now() - Date.parse(a.at) < LONG);
  useEffect(() => { if (!writing) return; const t = setInterval(load, 8000); return () => clearInterval(t); }, [writing, load]);
  const failed = data?.asked[0]?.status === "failed" && Date.now() - Date.parse(data.asked[0].at) < 86_400_000 ? data.asked[0] : null;
  const show = (m: Listed) => go("/api/memos", { action: m.public ? "withdraw" : "publish", company: m.id }, m.public ? "It leaves the site in about a minute." : "Everyone can read it in about a minute.").then(load);
  return (
    <section id="memos"><div className="head"><h2>Memos</h2><p className="note">Private until you show one to everyone</p></div>
      <form className="row-of" onSubmit={(e) => { e.preventDefault(); go("/api/memos", { action: "write", company: name }, "The memo is written.", async (id) => Boolean((await load())?.asked.some((a) => a.request === id))).then(load); }}>
        <label className="wide">Company, or “Name | https://website” for one that is not in the search<input list="memo-names" value={name} required disabled={busy} onChange={(e) => setName(e.target.value)} /></label><datalist id="memo-names">{names.map((n) => <option key={n} value={n} />)}</datalist>
        <button className="more main" disabled={busy || Boolean(writing) || !name.trim()}>Write a memo</button></form>
      <p className="note">A memo costs less than $1 of the month’s budget and takes about ten minutes.</p>
      {trouble && <p className="down" role="alert">{trouble}</p>}
      <Told note={note} />
      {writing && <p role="status">Writing a memo on {writing.asked}: {writing.message.toLowerCase()}. You can leave this page.</p>}
      {failed && !writing && <p className="down">The memo on {failed.asked} was not written. {failed.message}</p>}
      {data && (data.memos.length ? <div className="scroll"><table className="desk-list"><thead><tr><th>Memo</th><th className="wide-only">Written</th><th>Claude</th><th>Gemini</th><th className="wide-only">Who can read it</th><th></th></tr></thead><tbody>
        {data.memos.map((m) => <tr key={m.id}><td><Link href={`/memo/${m.id}`}><b>{m.name}</b></Link></td><td className="wide-only">{shortDate(m.at.slice(0, 10))}</td>{[0, 1].map((i) => <td key={i}><span className={`tag s-${m.stances[i]}`}>{STANCE[m.stances[i]] ?? "–"}</span></td>)}<td className="wide-only">{m.public ? "Everyone" : "Only you"}</td>
          <td><button type="button" className="more" disabled={busy} onClick={() => show(m)}>{m.public ? "Make it private" : "Show to everyone"}</button></td></tr>)}</tbody></table></div> : <p>No memo yet.</p>)}
    </section>);
}

/** The companies that the agent looks at every week. A choice of the owner counts from the next run, which it starts itself. */
export function Following({ followed, slots, names }: { followed: Followed[]; slots: number; names: string[] }) {
  const [name, setName] = useState("");
  const [changed, setChanged] = useState<string[]>([]);
  const { busy, note, go } = useRun();
  return (
    <section id="following"><div className="head"><h2>Followed companies</h2><p className="note">{followed.length} of {slots} places. The agent fills the free ones itself, a few each day</p></div>
      <form className="row-of" onSubmit={(e) => { e.preventDefault(); go("/api/memos/follow", { action: "follow", company: name }, "Saved. The agent researches it in the run that has just started, and then every week."); }}>
        <label className="wide">Company, or “Name | https://website” for one that is not in the search<input list="follow-names" value={name} required disabled={busy} onChange={(e) => setName(e.target.value)} /></label><datalist id="follow-names">{names.map((n) => <option key={n} value={n} />)}</datalist>
        <button className="more main" disabled={busy || !name.trim()}>Follow every week</button></form>
      <Told note={note} />
      {followed.length > 0 && <div className="scroll"><table className="desk-list"><thead><tr><th>Company</th><th className="wide-only">Followed since</th><th>Chosen by</th><th></th></tr></thead><tbody>
        {followed.map((f) => <tr key={f.id}><td>{f.page ? <Link href={`/memos/${f.id}`}><b>{f.name}</b></Link> : <b>{f.name}</b>}</td><td className="wide-only">{shortDate(f.since)}</td><td>{f.by === "owner" ? "You" : f.by === "analyst" ? "AI’s Picks" : "The agent"}</td>
          <td><button type="button" className="more" disabled={busy || changed.includes(f.id)} onClick={() => { setChanged((c) => [...c, f.id]); go("/api/memos/follow", { action: "stop", company: f.id }, `Saved. ${f.name} leaves the list with the run that has just started.`).then((good) => { if (!good) setChanged((c) => c.filter((x) => x !== f.id)); }); }}>{changed.includes(f.id) ? "Stopping" : "Stop"}</button></td></tr>)}</tbody></table></div>}
    </section>);
}
