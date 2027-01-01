import type { Metadata } from "next";
import Link from "@/components/Link";
import { MemoView } from "@/components/MemoView";
import { signedIn } from "@/lib/admin";
import { canRead, one, open } from "@/lib/memos";

type Props = { params: Promise<{ id: string }> };
export const dynamic = "force-dynamic";
export async function generateMetadata({ params }: Props): Promise<Metadata> { const id = (await params).id, shown = open.find((x) => x.id === id); return shown ? { title: `Memo on ${shown.name}` } : { title: "Memo", robots: { index: false, follow: false } }; }

export default async function Page({ params }: Props) {
  const { id } = await params, shown = open.find((x) => x.id === id);
  if (shown) return <MemoView m={shown} />;
  const mine = await signedIn(), m = mine && canRead() ? await one(id).catch(() => null) : null;
  if (m) return <><p className="only-you noprint">Only you can read this memo. <Link href="/admin#memos">Back to Admin</Link> <Link href={`/memos/${m.company}`}>Company page</Link></p><MemoView m={m} first="ko" /></>;
  // A stranger must not learn from this page if a private memo exists.
  return <section className="lead"><h1>There is no public memo here</h1><p><Link href="/memos">See all followed companies</Link></p></section>;
}
