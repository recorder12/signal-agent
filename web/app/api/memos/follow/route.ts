import { dispatch, give, guarded, newRequest, Trouble } from "@/lib/admin";

export const POST = (request: Request) => guarded(request, async () => {
  const b = await request.json().catch(() => ({})), company = typeof b.company === "string" ? b.company.replaceAll(",", " ").trim().slice(0, 160) : "";
  if (!["follow", "stop", "reset"].includes(b.action) || !company) throw new Trouble("Give the name of a company.");
  const id = newRequest();
  await dispatch("follow.yml", { action: b.action, companies: company, request: id });
  return give({ request: id, workflow: "follow.yml" });
});
