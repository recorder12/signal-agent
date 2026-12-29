import { give, missing, signedIn } from "@/lib/admin";
import { canRead } from "@/lib/memos";

/** Tells the page if there is an owner to sign in, and if it is the one who looks. */
export const dynamic = "force-dynamic";
export async function GET() { return give({ set: missing().length === 0 && canRead(), in: await signedIn() }); }
