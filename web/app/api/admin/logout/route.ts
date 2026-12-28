import { cookies } from "next/headers";
import { COOKIE, foreign, give } from "@/lib/admin";

export async function POST(request: Request) {
  const no = foreign(request);
  if (no) return no;
  (await cookies()).delete(COOKIE);
  return give({ ok: true });
}
