import { file, give, guarded } from "@/lib/admin";

/** What the owner chose so far, as it stands in the repository now. */
export const GET = (request: Request) => guarded(request, async () => {
  const [models, review, topics] = await Promise.all(["models", "company_review", "filing_topics"].map((n) => file(`signal_agent/${n}.json`).then(JSON.parse)));
  return give({ models, review, topics });
});
