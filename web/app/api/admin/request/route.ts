import { inflateRawSync } from "node:zlib";
import { github, give, guarded, Trouble } from "@/lib/admin";

type Raw = { id: number; display_title: string; html_url: string; status: string; conclusion: string | null };

/** GitHub gives the file as it is, or inside a zip. A zip lists its files at the end, with the size and place of each. */
function read(data: Buffer) {
  try {
    if (data.subarray(0, 2).toString() !== "PK") return JSON.parse(data.toString("utf8"));
    const list = data.readUInt32LE(data.lastIndexOf(Buffer.from([0x50, 0x4b, 5, 6])) + 16);
    const how = data.readUInt16LE(list + 10), size = data.readUInt32LE(list + 20), at = data.readUInt32LE(list + 42);
    const from = at + 30 + data.readUInt16LE(at + 26) + data.readUInt16LE(at + 28), body = data.subarray(from, from + size);
    return JSON.parse((how === 8 ? inflateRawSync(body, { maxOutputLength: 20_000_000 }) : body).toString("utf8"));
  } catch { return { ok: false, message: "The answer of the run could not be read. Open the run to see it." }; }
}

/** How far a change is. When its run has ended, also what the run answered. */
export const GET = (request: Request) => guarded(request, async () => {
  const q = new URL(request.url).searchParams, id = q.get("id") ?? "", workflow = q.get("workflow") ?? "";
  if (!/^r[0-9a-f]{16}$/.test(id) || !["admin.yml", "company-review.yml", "filing-keywords.yml", "memo.yml", "follow.yml"].includes(workflow)) throw new Trouble("There is no such request.");
  const runs = (await (await github(`/actions/workflows/${workflow}/runs?per_page=20`)).json()).workflow_runs as Raw[];
  const run = runs.find((r) => r.display_title.endsWith(id));
  if (!run) return give({ status: "sent" });
  if (run.status !== "completed") return give({ status: run.status === "in_progress" ? "running" : "waiting", url: run.html_url });
  const good = run.conclusion === "success";
  if (workflow !== "admin.yml") return give({ status: "ended", url: run.html_url, result: { ok: good, message: good ? "Changed." : "GitHub refused this change. Open the run to see why." } });
  const { artifacts } = await (await github(`/actions/runs/${run.id}/artifacts`)).json();
  const made = artifacts?.[0];
  if (!made) return give({ status: "ended", url: run.html_url, result: { ok: false, message: "The run ended without an answer. Open it to see why." } });
  return give({ status: "ended", url: run.html_url, result: read(Buffer.from(await (await github(`/actions/artifacts/${made.id}/zip`)).arrayBuffer())) });
});
