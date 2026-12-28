import { dispatch, give, guarded, newRequest, Trouble } from "@/lib/admin";
import tasks from "@/lib/ai_tasks.json";

const text = (v: unknown, most: number) => (typeof v === "string" ? v.slice(0, most + 1) : "");

/** Sends one change to its workflow. The workflow checks it again and decides. */
export const POST = (request: Request) => guarded(request, async () => {
  const b = await request.json().catch(() => ({})), id = newRequest(), action = text(b.action, 20), name = text(b.name, 60);
  if (["test", "apply", "model", "restore"].includes(action)) {
    if (!tasks.some((t) => t.id === name) && !(action === "restore" && ["models", "companies", "keywords"].includes(name))) throw new Trouble("There is no such task.");
    const inputs: Record<string, string> = { action, name, request: id };
    if (action === "test" || action === "apply") {
      inputs.text = text(b.text, 20_000);
      if (inputs.text.length > 20_000) throw new Trouble("The prompt may have at most 20,000 characters.");
    }
    if (action === "test" || action === "model") { inputs.provider = text(b.provider, 10); inputs.model = text(b.model, 60); }
    if (action === "restore") inputs.sha = text(b.sha, 40);
    await dispatch("admin.yml", inputs);
    return give({ request: id, workflow: "admin.yml" });
  }
  if (action === "companies") {
    const companies = text(b.companies, 500).trim();
    if (!["approve", "hide", "reset"].includes(b.what) || !companies) throw new Trouble("Give at least one company.");
    await dispatch("company-review.yml", { action: b.what, companies, request: id });
    return give({ request: id, workflow: "company-review.yml" });
  }
  if (action === "keywords") {
    const group = text(b.group, 60).trim();
    if (!["add", "remove"].includes(b.what) || !group) throw new Trouble("Give the name of a group.");
    await dispatch("filing-keywords.yml", { action: b.what, group, keywords: text(b.keywords, 2000).trim(), request: id });
    return give({ request: id, workflow: "filing-keywords.yml" });
  }
  throw new Trouble("There is no such action.");
});
