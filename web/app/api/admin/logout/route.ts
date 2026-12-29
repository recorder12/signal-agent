import { cookies } from "next/headers";
import { COOKIE, HINT, foreign, give } from "@/lib/admin";

export async function POST(request: Request) {
  const no = foreign(request);
  if (no) return no;
  const jar = await cookies();
  jar.delete(COOKIE);
  jar.delete(HINT);
  return give({ ok: true });
}
