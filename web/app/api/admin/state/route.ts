import { dispatch, github, give, guarded, Trouble } from "@/lib/admin";
import { AGENTS, type Run } from "@/lib/agents";

type Raw = { id: number; html_url: string; status: string; conclusion: string | null; run_started_at: string; updated_at: string };
const tidy = (r: Raw): Run => ({
  id: r.id, url: r.html_url, at: r.run_started_at,
  status: r.status === "in_progress" ? "running" : r.status !== "completed" ? "waiting" : r.conclusion === "success" ? "done" : r.conclusion === "cancelled" || r.conclusion === "skipped" ? "stopped" : "failed",
  seconds: r.status === "completed" ? Math.round((Date.parse(r.updated_at) - Date.parse(r.run_started_at)) / 1000) : null,
});
const last = async (file: string) => ((await (await github(`/actions/workflows/${file}/runs?per_page=5`)).json()).workflow_runs as Raw[]).map(tidy);

/** The last run of every agent, as GitHub recorded it. A run that a newer one replaced says nothing, so it is left out. */
export const GET = (request: Request) => guarded(request, async () => {
  const rows = await Promise.all(AGENTS.map(async (a) => { const runs = await last(a.file); return [a.file, runs.find((r) => r.status !== "stopped") ?? null] as const; }));
  return give({ runs: Object.fromEntries(rows) });
});

export const POST = (request: Request) => guarded(request, async () => {
  const { file } = await request.json().catch(() => ({}));
  if (!AGENTS.some((a) => a.file === file)) throw new Trouble("There is no such agent.");
  if ((await last(file)).some((r) => r.status === "running" || r.status === "waiting")) throw new Trouble("This agent is already running.", 409);
  await dispatch(file);
  return give({ ok: true });
});
