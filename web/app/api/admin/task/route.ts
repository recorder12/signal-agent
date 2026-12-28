import { file, github, give, guarded, Trouble } from "@/lib/admin";
import tasks from "@/lib/ai_tasks.json";
import type { Version } from "@/lib/agents";

const OTHER: Record<string, string> = { models: "signal_agent/models.json", companies: "signal_agent/company_review.json", keywords: "signal_agent/filing_topics.json" };

/** The prompt that is live now with its older versions, or with ?sha= the text of one version. */
export const GET = (request: Request) => guarded(request, async () => {
  const q = new URL(request.url).searchParams, id = q.get("id") ?? "", sha = q.get("sha");
  const path = OTHER[id] ?? (tasks.some((t) => t.id === id) ? `prompts/${id}.md` : null);
  if (!path) throw new Trouble("There is no such task.");
  if (sha) {
    if (!/^[0-9a-f]{40}$/.test(sha)) throw new Trouble("This is not a version.");
    return give({ text: await file(path, sha) });
  }
  const [text, commits] = await Promise.all([file(path), github(`/commits?path=${path}&sha=main&per_page=20`).then((r) => r.json())]);
  const versions: Version[] = commits.map((c: { sha: string; commit: { committer: { date: string }; message: string } }) => ({ sha: c.sha, date: c.commit.committer.date, message: c.commit.message.split("\n")[0] }));
  return give({ text, versions });
});
