import { cookies } from "next/headers";
import { COOKIE, HINT, enter, foreign, give, missing, say, session } from "@/lib/admin";

export async function POST(request: Request) {
  const no = foreign(request);
  if (no) return no;
  if (missing().length) return say("The Admin page is not set up yet.", 503);
  const given = await request.json().then((b) => (typeof b?.password === "string" ? b.password.slice(0, 200) : ""), () => "");
  const answer = enter(given, (request.headers.get("x-forwarded-for") ?? "").split(",")[0].trim() || "unknown");
  if (answer !== "yes") {
    await new Promise((r) => setTimeout(r, 800));
    return answer === "wait" ? say("Too many wrong passwords. Try again in 15 minutes.", 429) : say("The password is not right.", 401);
  }
  const s = session();
  const how = { secure: process.env.NODE_ENV === "production" && !process.env.GITHUB_API, sameSite: "strict" as const, path: "/", maxAge: s.maxAge }, jar = await cookies();
  jar.set(COOKIE, s.value, { ...how, httpOnly: true });
  jar.set(HINT, "1", how);
  return give({ ok: true });
}
