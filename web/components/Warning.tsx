import Link from "next/link";
import { failed } from "@/lib/supervisor";

export function Warning({ agents }: { agents: string[] }) {
  const problems = failed(...agents);
  if (!problems.length) return null;
  return (
    <p className="warning" role="status"><b>The supervisor found a problem here.</b> {problems.map((p) => p.check).join(". ")}. <Link href="/supervisor">See the check</Link></p>
  );
}
