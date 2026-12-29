// The agents that the owner can start, with the workflow of each.
export const AGENTS = [
  { file: "layer-1.yml", name: "Papers", when: "Every day" }, { file: "patents.yml", name: "Patents", when: "Every day" }, { file: "filings.yml", name: "Company filings", when: "Every day" },
  { file: "funding.yml", name: "Funding", when: "Every day" }, { file: "hiring.yml", name: "Hiring", when: "Every day" }, { file: "spread.yml", name: "Layer 2, Spread", when: "Every day" },
  { file: "layer-3.yml", name: "Layer 3, Formation", when: "Mondays" }, { file: "shortage.yml", name: "Layer 4, Bottlenecks", when: "Every day" }, { file: "companies.yml", name: "Companies", when: "Every day" }, { file: "startups.yml", name: "Startups", when: "Every day" },
  { file: "picks.yml", name: "AI’s Picks", when: "Thursdays", ask: "This writes one more report with new memos. It costs about $4." },
  { file: "report.yml", name: "Weekly report", when: "Wednesdays", ask: "This writes one more report for the same week. The old ones stay." }, { file: "supervisor.yml", name: "Supervisor", when: "After every run" },
] as { file: string; name: string; when: string; ask?: string }[];
export type Run = { id: number; url: string; status: "waiting" | "running" | "done" | "failed" | "stopped"; at: string; seconds: number | null };
export type Version = { sha: string; date: string; message: string };
export type TestRow = { provider: string; model: string; question: string; made_up: boolean; before: string; after: string; problem: string };
export type Result = { ok: boolean; message: string; rows?: TestRow[]; cost?: number };
