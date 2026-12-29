import { dispatch, give, guarded, newRequest, Trouble } from "@/lib/admin";
import { canRead, list } from "@/lib/memos";

const down = () => { throw new Trouble("The database did not answer. Check MONGODB_URI in the settings of Vercel.", 502); };
export const GET = (request: Request) => guarded(request, async () => {
  if (!canRead()) throw new Trouble("Save MONGODB_URI in the settings of Vercel first.", 503);
  return give(await list().catch(down));
});

export const POST = (request: Request) => guarded(request, async () => {
  const b = await request.json().catch(() => ({})), company = typeof b.company === "string" ? b.company.trim().slice(0, 160) : "";
  if (!["write", "publish", "withdraw"].includes(b.action) || !company) throw new Trouble("Give the name of a company.");
  if (b.action === "write" && canRead()) {
    const { asked } = await list().catch(down);
    // A memo takes about ten minutes. One that says "writing" for much longer has died.
    if (asked.some((a) => a.status === "writing" && Date.now() - Date.parse(a.at) < 45 * 60_000)) throw new Trouble("Another memo is being written. Wait until it is done.", 409);
  }
  const id = newRequest();
  await dispatch("memo.yml", { action: b.action, company, request: id });
  return give({ request: id, workflow: "memo.yml" });
});
