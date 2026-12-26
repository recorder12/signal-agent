import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

export type Status = "pass" | "fail" | "unknown" | "waiting";
export type Check = { agent: string; check: string; status: Status; detail: string };
type Day = Record<Status, number> & { at: string; problems: string[]; restarted: string[] };
export type Supervisor = Day & { checks: Check[]; history: Day[] };

const path = join(process.cwd(), "data", "supervisor.json");
export const supervisor: Supervisor | null = existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : null;
export const failed = (...agents: string[]) => supervisor?.checks.filter((c) => c.status === "fail" && agents.includes(c.agent)) ?? [];
