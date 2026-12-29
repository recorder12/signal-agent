"use client";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Following, Memos, type Followed } from "@/components/MemoDesk";
import tasks from "@/lib/ai_tasks.json";
import { AGENTS, type Result, type Run, type Version } from "@/lib/agents";

type Cost = { calls: number; usd: number; last: string; model: string; with: Record<string, number> };
type Usage = { claude: { spent: number; cap: number; mode: string }; gemini: { spent: number; cap: number; mode: string }; tasks?: Record<string, Record<string, Cost>> };
type Task = { id: string; name: string; agent: string; does: string; auto: string; fixed?: string; search?: boolean; example?: boolean; claude?: string[]; gemini?: string[] };
type Lists = { models: Record<string, Record<string, { model: string; since: string }>>; review: { approved: string[]; hidden: string[] }; topics: { id: string; name: string; phrases: string[] }[] };
type Sent = { status: "sending" | "sent" | "waiting" | "running" | "ended"; url?: string; result?: Result };

const MODEL: Record<string, string> = { "claude-haiku-5-5": "Claude Haiku 5.5", "claude-sonnet-5-6": "Claude Sonnet 5.6", "claude-opus-5-6": "Claude Opus 5.6", "gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite", "gemini-3.8-flash": "Gemini 3.8 Flash" };
const FIRM = { claude: "Claude", gemini: "Gemini" } as const;
const TASKS = tasks as Task[];
const usd = (n: number) => (n > 0 && n < 0.01 ? "under $0.01" : `$${n.toFixed(2)}`);
const when = (iso: string) => new Date(iso).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
const STATE = { waiting: "Waiting to start", running: "Running", done: "Finished", failed: "Failed", stopped: "Stopped" } as const;

async function call<T>(path: string, body?: unknown): Promise<T> {
  const r = await fetch(`/api/admin/${path}`, body === undefined ? undefined : { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }).catch(() => null);
  if (r?.status === 401) window.location.reload();
  const data = await r?.json().catch(() => null);
  if (!r?.ok) throw new Error(data?.error ?? "The site did not answer. Try again.");
  return data as T;
}

/** Sends a change and follows its run on GitHub until it has ended. */
function useSend(done?: (r: Result) => void) {
  const [sent, setSent] = useState<Sent | null>(null);
  const alive = useRef(true), after = useRef(done);
  after.current = done;
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  const send = useCallback(async (body: unknown) => {
    setSent({ status: "sending" });
    try {
      const { request, workflow } = await call<{ request: string; workflow: string }>("send", body);
      setSent({ status: "sent" });
      for (let i = 0; i < 200 && alive.current; i++) {
        await new Promise((r) => setTimeout(r, i < 3 ? 3000 : 5000));
        const now = await call<Sent>(`request?id=${request}&workflow=${workflow}`).catch(() => null);
        if (!now || !alive.current) continue;
        setSent(now);
        if (now.status === "ended") { if (now.result) after.current?.(now.result); return; }
      }
      if (alive.current) setSent({ status: "ended", result: { ok: false, message: "No answer after a long time. Look at the runs on GitHub." } });
    } catch (e) { if (alive.current) setSent({ status: "ended", result: { ok: false, message: (e as Error).message } }); }
  }, []);
  return { sent, send, busy: sent != null && sent.status !== "ended", clear: () => setSent(null) };
}

function Progress({ sent }: { sent: Sent | null }) {
  if (!sent) return null;
  const run = sent.url && <> <a href={sent.url}>Open the run</a></>;
  if (sent.status !== "ended") return <p className="note" role="status">{sent.status === "running" ? "GitHub is working on it. This takes about a minute." : "Sent to GitHub. Waiting for it to start."}{run}</p>;
  return <p role="status" className={sent.result?.ok ? "up" : "down"}>{sent.result?.message}{run}</p>;
}

/** A button that asks once more, in its own place. */
function Sure({ children, ask, yes, disabled, onYes }: { children: ReactNode; ask: string; yes: string; disabled?: boolean; onYes: () => void }) {
  const [open, setOpen] = useState(false);
  if (!open) return <button type="button" className="more" disabled={disabled} onClick={() => setOpen(true)}>{children}</button>;
  return <span className="sure">{ask} <button type="button" className="more" autoFocus onClick={() => { setOpen(false); onYes(); }}>{yes}</button><button type="button" className="more" onClick={() => setOpen(false)}>No</button></span>;
}

function Updates() {
  const [runs, setRuns] = useState<Record<string, Run | null> | null>(null);
  const [trouble, setTrouble] = useState("");
  const [started, setStarted] = useState<Record<string, number>>({});
  const load = useCallback(() => call<{ runs: Record<string, Run | null> }>("state").then((r) => { setRuns(r.runs); setTrouble(""); }, (e) => setTrouble(e.message)), []);
  // A started run needs a few seconds to appear, so the button stays quiet for that time.
  const fresh = (f: string) => Boolean(started[f] && Date.now() - started[f] < 25_000 && !(runs?.[f] && Date.parse(runs[f]!.at) > started[f] - 5000));
  const moving = AGENTS.some((a) => fresh(a.file) || runs?.[a.file]?.status === "running" || runs?.[a.file]?.status === "waiting");
  useEffect(() => { load(); }, [load]);
  useEffect(() => { const t = setInterval(load, moving ? 6000 : 60_000); return () => clearInterval(t); }, [load, moving]);
  const start = async (file: string) => {
    setStarted((s) => ({ ...s, [file]: Date.now() }));
    try { await call("state", { file }); setTimeout(load, 4000); } catch (e) { setTrouble((e as Error).message); setStarted((s) => ({ ...s, [file]: 0 })); }
  };
  return (
    <section id="agents"><div className="head"><h2>Update now</h2><p className="note">Agents also run by themselves. New numbers are on the site about a minute after a run has ended.</p></div>
      {trouble && <p className="down" role="alert">{trouble}</p>}
      <div className="scroll"><table className="desk"><thead><tr><th>Agent</th><th>Runs by itself</th><th>Last run</th><th>Started</th><th>Took</th><th></th></tr></thead><tbody>
        {AGENTS.map((a) => { const r = runs?.[a.file], busy = fresh(a.file) || r?.status === "running" || r?.status === "waiting"; return (
          <tr key={a.file}><td><b>{a.name}</b></td><td>{a.when}</td>
            <td className={r?.status === "failed" ? "down" : r?.status === "done" && !fresh(a.file) ? "up" : ""}>{fresh(a.file) ? "Starting" : !runs ? "…" : r ? <a href={r.url}>{STATE[r.status]}</a> : "Never"}</td>
            <td>{r ? when(r.at) : "–"}</td><td>{r?.seconds != null ? (r.seconds < 90 ? `${r.seconds} s` : `${Math.round(r.seconds / 60)} min`) : "–"}</td>
            <td>{a.ask ? <Sure ask={a.ask} yes="Run it" disabled={busy || !runs} onYes={() => start(a.file)}>Run now</Sure> : <button type="button" className="more" disabled={busy || !runs} onClick={() => start(a.file)}>Run now</button>}</td></tr>); })}
      </tbody></table></div>
    </section>);
}

function Models({ task, costs, chosen, reload }: { task: Task; costs?: Record<string, Cost>; chosen: Lists["models"][string] | undefined; reload: () => void }) {
  const { sent, send, busy } = useSend((r) => r.ok && reload());
  const [want, setWant] = useState<Record<string, string>>({});
  if (task.fixed) return <p>{task.auto}. <span className="soft">{task.fixed}</span></p>;
  return <>
    {(["claude", "gemini"] as const).filter((p) => task[p]).map((p) => { const now = chosen?.[p]?.model ?? "auto", c = costs?.[p], pick = want[p] ?? now; return (
      <div key={p} className="pick"><label>{FIRM[p]} model<select value={pick} disabled={busy} onChange={(e) => setWant({ ...want, [p]: e.target.value })}>
        <option value="auto">Let the agent decide</option>
        {task[p]!.map((m) => <option key={m} value={m}>{MODEL[m]}{c?.with[m] != null ? `, about ${usd(c.with[m])} a month` : ""}</option>)}
      </select></label>
        <button type="button" className="more" disabled={busy || pick === now} onClick={() => send({ action: "model", name: task.id, provider: p, model: pick })}>Use this model</button></div>); })}
    <p className="note">Without a choice: {task.auto}. The price is what the calls of the last 30 days would have cost{task.search ? ". For a task that searches the web it appears after its next run" : ""}. A choice stays even when the budget runs low, until the cap stops everything.</p>
    <Progress sent={sent} />
  </>;
}

function Compare({ result }: { result: Result }) {
  return <div className="tests">{result.rows?.map((r, i) => (
    <div key={i} className="test"><h4>{r.made_up ? "Made-up question" : `Question ${i + 1}`}, {MODEL[r.model] ?? r.model}</h4>
      {r.problem && <p className="down">{r.problem}</p>}
      <details><summary>Show the question</summary><pre>{r.question}</pre></details>
      <div className="two"><div><h4>Prompt that is live</h4><pre>{neat(r.before)}</pre></div><div><h4>Your prompt</h4><pre>{neat(r.after)}</pre></div></div>
    </div>))}
    {result.cost != null && result.rows && result.rows.length > 0 && <p className="note">This test cost {usd(result.cost)}.</p>}</div>;
}
/** JSON is easier to compare with one field on a line. */
const neat = (s: string) => { try { return JSON.stringify(JSON.parse(s.match(/\{[\s\S]*\}/)?.[0] ?? ""), null, 1); } catch { return s || "No answer"; } };

function Prompt({ task }: { task: Task }) {
  const [live, setLive] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [versions, setVersions] = useState<Version[]>([]);
  const [trouble, setTrouble] = useState("");
  const [passed, setPassed] = useState("");
  const tried = useRef("");
  const load = useCallback((keep = false) => call<{ text: string; versions: Version[] }>(`task?id=${task.id}`).then((r) => { setLive(r.text); if (!keep) setText(r.text); setVersions(r.versions); }, (e) => setTrouble(e.message)), [task.id]);
  useEffect(() => { load(); }, [load]);
  const test = useSend((r) => setPassed(r.ok ? tried.current : ""));
  const change = useSend((r) => { if (r.ok) { setPassed(""); test.clear(); load(); } });
  if (live == null) return <p className="note">{trouble || "Loading the prompt."}</p>;
  const same = text.trim() === live.trim(), busy = test.busy || change.busy, first = live.split("\n")[0];
  return <>
    <div className="prompt"><textarea aria-label="Prompt text" value={text} spellCheck={false} rows={Math.min(28, text.split("\n").length + 6)} disabled={busy} onChange={(e) => setText(e.target.value)} /></div>
    {text.trimStart().split("\n")[0].trim() !== first.trim() && <p className="down">Keep the first line as it is: “{first.slice(0, 90)}…”. The bills are matched by it.</p>}
    <div className="row-of">
      <button type="button" className="more" disabled={same || busy} onClick={() => { tried.current = text; setPassed(""); test.send({ action: "test", name: task.id, text }); }}>Test on real questions</button>
      <button type="button" className="more main" disabled={same || busy || passed !== text} onClick={() => change.send({ action: "apply", name: task.id, text })}>Put it live</button>
      {!same && <button type="button" className="more" disabled={busy} onClick={() => { setText(live); setPassed(""); }}>Undo my edits</button>}
    </div>
    <p className="note">{same ? "Edit the prompt, then test it." : passed === text ? "This text passed the test. Compare the answers before you put it live." : "Only a text that passed the test can go live."}{task.example && " Real questions of this task hold words of community members and are not stored, so the test uses made-up ones."}</p>
    <Progress sent={test.sent} />
    {test.sent?.result && <Compare result={test.sent.result} />}
    <Progress sent={change.sent} />
    <h3>Older versions</h3>
    <Versions name={task.id} versions={versions} busy={busy} send={change.send} show={(sha) => call<{ text: string }>(`task?id=${task.id}&sha=${sha}`).then((r) => { setText(r.text); setPassed(""); }, (e) => setTrouble(e.message))} />
    {trouble && <p className="down">{trouble}</p>}
  </>;
}

function Versions({ name, versions, busy, send, show }: { name: string; versions: Version[]; busy: boolean; send: (b: unknown) => void; show?: (sha: string) => void }) {
  if (versions.length < 2) return <p className="soft">There is only the first version.</p>;
  return <ul className="versions">{versions.map((v, i) => <li key={v.sha}><time dateTime={v.date}>{when(v.date)}</time><span>{v.message}</span>
    {i === 0 ? <span className="soft">Live now</span> : <span className="row-of">{show && <button type="button" className="more" disabled={busy} onClick={() => show(v.sha)}>Open in the editor</button>}
      <Sure ask="Make this version live again?" yes="Yes" disabled={busy} onYes={() => send({ action: "restore", name, sha: v.sha })}>Go back to this</Sure></span>}</li>)}</ul>;
}

function History({ name, title, after }: { name: string; title: string; after: () => void }) {
  const [versions, setVersions] = useState<Version[] | null>(null);
  const [trouble, setTrouble] = useState("");
  const load = useCallback(() => call<{ versions: Version[] }>(`task?id=${name}`).then((r) => setVersions(r.versions), (e) => setTrouble(e.message)), [name]);
  const { sent, send, busy } = useSend((r) => { if (r.ok) { load(); after(); } });
  return <details className="when" onToggle={(e) => { if (e.currentTarget.open && !versions) load(); }}><summary><u>{title}</u></summary>{trouble ? <p className="down">{trouble}</p> : versions ? <Versions name={name} versions={versions} busy={busy} send={send} /> : <p>Loading.</p>}<Progress sent={sent} /></details>;
}

function Tasks({ usage, lists, reload }: { usage: Usage; lists: Lists | null; reload: () => void }) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <section id="tasks"><div className="head"><h2>AI tasks</h2><p className="note">Each task has one prompt and its model. Open one to change it.</p></div>
      <div className="items"><p className="cols task" aria-hidden="true"><span>Task</span><span>Agent</span><span>Model</span><span>Calls, 30 days</span><span>Cost, 30 days</span></p>
        {TASKS.map((t) => { const c = Object.values(usage.tasks?.[t.id] ?? {}), mine = lists?.models[t.id]; return (
          <details key={t.id} className="line-item task" open={open === t.id} onToggle={(e) => { if (e.currentTarget.open) setOpen(t.id); else if (open === t.id) setOpen(null); }}>
            <summary><b>{t.name}</b><span>{t.agent}</span><span className={mine && Object.keys(mine).length ? "" : "soft"}>{mine && Object.keys(mine).length ? Object.values(mine).map((m) => MODEL[m.model] ?? m.model).join(", ") : "Agent decides"}</span>
              <span data-label="Calls">{c.reduce((a, b) => a + b.calls, 0) || "–"}</span><span data-label="Cost">{c.length ? usd(c.reduce((a, b) => a + b.usd, 0)) : "–"}</span></summary>
            {open === t.id && <div className="inside"><p>{t.does}</p><h3>Model</h3><Models task={t} costs={usage.tasks?.[t.id]} chosen={mine} reload={reload} /><h3>Prompt</h3><Prompt task={t} /></div>}
          </details>); })}
      </div>
      <History name="models" title="Earlier choices of models" after={reload} />
    </section>);
}

function Companies({ lists, companies, reload }: { lists: Lists | null; companies: { name: string; ticker: string }[]; reload: () => void }) {
  const [name, setName] = useState("");
  const { sent, send, busy } = useSend((r) => { if (r.ok) { setName(""); reload(); } });
  const go = (what: string, who: string) => send({ action: "companies", what, companies: who });
  return (
    <section id="companies"><div className="head"><h2>Companies in the search</h2><p className="note">Hide one that does not belong in the search, or mark one as reviewed</p></div>
      <form className="row-of" onSubmit={(e) => e.preventDefault()}><label>Name or ticker<input list="all-companies" value={name} disabled={busy} onChange={(e) => setName(e.target.value)} /></label><datalist id="all-companies">{companies.map((c) => <option key={c.name} value={c.name}>{c.ticker}</option>)}</datalist>
        <button type="button" className="more" disabled={busy || !name.trim()} onClick={() => go("hide", name)}>Hide</button><button type="button" className="more" disabled={busy || !name.trim()} onClick={() => go("approve", name)}>Mark as reviewed</button></form>
      <Progress sent={sent} />
      {lists && (["hidden", "approved"] as const).map((k) => <div key={k}><h3>{k === "hidden" ? "Hidden" : "Reviewed"}</h3>{lists.review[k].length ? <ul className="chosen">{lists.review[k].map((n) => <li key={n}>{n} <button type="button" className="more" disabled={busy} onClick={() => go("reset", n)}>Undo</button></li>)}</ul> : <p className="soft">None</p>}</div>)}
      <p className="note">A company that you show again comes back with the next run of Companies.</p>
      <History name="companies" title="Earlier choices of companies" after={reload} />
    </section>);
}

function Keywords({ lists, reload }: { lists: Lists | null; reload: () => void }) {
  const [group, setGroup] = useState("");
  const [words, setWords] = useState("");
  const { sent, send, busy } = useSend((r) => { if (r.ok) { setGroup(""); setWords(""); reload(); } });
  return (
    <section id="keywords"><div className="head"><h2>Filing keywords</h2><p className="note">Company filings are searched for these. Changes count from the next run</p></div>
      <form className="row-of" onSubmit={(e) => { e.preventDefault(); send({ action: "keywords", what: "add", group, keywords: words }); }}>
        <label>Group<input list="groups" value={group} disabled={busy} onChange={(e) => setGroup(e.target.value)} /></label><datalist id="groups">{lists?.topics.map((t) => <option key={t.id} value={t.name} />)}</datalist>
        <label className="wide">Keywords, separated by commas<input value={words} disabled={busy} onChange={(e) => setWords(e.target.value)} /></label>
        <button className="more" disabled={busy || !group.trim() || !words.trim()}>Add</button></form>
      <Progress sent={sent} />
      {lists && <ul className="groups">{lists.topics.map((t) => <li key={t.id}><b>{t.name}</b><span>{t.phrases.join(", ")}</span><Sure ask={`Remove “${t.name}” with its ${t.phrases.length} keywords?`} yes="Remove" disabled={busy} onYes={() => send({ action: "keywords", what: "remove", group: t.name })}>Remove</Sure></li>)}</ul>}
      <History name="keywords" title="Earlier keywords" after={reload} />
    </section>);
}

const PARTS = [["memos", "Memos"], ["following", "Followed companies"], ["agents", "Update now"], ["tasks", "AI tasks"], ["companies", "Companies in the search"], ["keywords", "Filing keywords"]] as const;

export function Desk({ usage, followed, slots, names, companies }: { usage: Usage; followed: Followed[]; slots: number; names: string[]; companies: { name: string; ticker: string }[] }) {
  const [lists, setLists] = useState<Lists | null>(null);
  const [trouble, setTrouble] = useState("");
  const reload = useCallback(() => { call<Lists>("lists").then((r) => { setLists(r); setTrouble(""); }, (e) => setTrouble(e.message)); }, []);
  useEffect(reload, [reload]);
  return <>
    <section className="lead admin"><h1>Admin</h1>
      <p>Write and share memos, choose the companies to follow, start an agent, and change what the AI is told.</p>
      <p className="note">Claude {usd(usage.claude.spent)} of ${usage.claude.cap} this month{usage.claude.mode === "economy" ? ", so the agents choose the cheapest model" : ""}. Gemini {usd(usage.gemini.spent)} of ${usage.gemini.cap}. The caps cannot be changed here.</p>
      {trouble && <p className="down" role="alert">{trouble}</p>}</section>
    <nav className="jump" aria-label="Parts of this page">{PARTS.map(([id, name]) => <a key={id} href={`#${id}`}>{name}</a>)}</nav>
    <Memos names={names} /><Following followed={followed} slots={slots} names={names} /><Updates /><Tasks usage={usage} lists={lists} reload={reload} /><Companies lists={lists} companies={companies} reload={reload} /><Keywords lists={lists} reload={reload} />
  </>;
}
