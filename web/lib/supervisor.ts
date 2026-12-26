import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

export type Status = "pass" | "fail" | "unknown" | "waiting";
export type Check = { agent: string; check: string; status: Status; detail: string };
type Day = Record<Status, number> & { at: string; problems: string[]; restarted: string[] };
type Decision = { by: string | null; verdict: "trust" | "careful" | "do_not_trust"; summary: string; findings: { agent: string; problem: string; serious: boolean }[]; orders: { agent: string; why: string }[] };
export const VERDICT = { trust: "Can be trusted", careful: "Use with care", do_not_trust: "Do not trust today" } as const;
export type Supervisor = Day & { decision?: Decision | null; space?: { used_mb: number; limit_mb: number; share: number } | null; checks: Check[]; history: Day[] };

const path = join(process.cwd(), "data", "supervisor.json");
export const supervisor: Supervisor | null = existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : null;
export const failed = (...agents: string[]) => supervisor?.checks.filter((c) => c.status === "fail" && agents.includes(c.agent)) ?? [];
