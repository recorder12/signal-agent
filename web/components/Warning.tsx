import Link from "@/components/Link";
import { failed } from "@/lib/supervisor";

export function Warning({ agents }: { agents: string[] }) {
  const problems = failed(...agents);
  if (!problems.length) return null;
  return (
    <p className="warning" role="status"><b>The supervisor found a problem here.</b> {problems[0].detail}{problems.length > 1 && ` And ${problems.length - 1} more.`} <Link href="/supervisor">See the check</Link></p>
  );
}
