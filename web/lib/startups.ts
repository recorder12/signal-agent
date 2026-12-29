import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Source } from "./layer3";
import type { Startup } from "./startup";

export type Proof = { url: string; state: "seen" | "closed" };
export type Event = Proof & { date: string; kind: string; title: string; more?: string[]; found?: string };
export type Round = Proof & { name: string; date: string; amount: number | null; lead: string; investors: string[] };
export type Profile = {
  id: string; name: string; at: string; looked: string; does: string; website: string; same: string;
  problem: (Proof & { text: string }) | null; customers: (Proof & { text: string }) | null; stage: (Proof & { name: string; date: string }) | null; after_stage: { date: string; sold: number } | null;
  rounds: Round[]; people: (Proof & { name: string; role: string; before: string; on_form: boolean })[]; officers: { name: string; roles: string[] }[]; vision: (Proof & { who: string; says: string; date: string })[];
  rivals: (Proof & { name: string; why: string; inferred: boolean })[]; related: (Proof & { name: string; how: string })[]; events: Event[]; not_found: string[];
  check: { rows: number; kept: number; closed: number; lost: number; second_model: boolean }; followed: { since: string; by: "agent" | "owner" | "analyst" } | null;
  record?: { legal: string; city: string; state: string; founded: number; industry: string; patents: number; topics: { layer: number; name: string; page: string }[]; signs: string[]; layers: number[]; cik: string; yc: { batch: string; url: string; team: number | null } | null;
    grants: { count: number; usd: number; last: string; agency: string; title: string } | null; raises: { date: string; sold: number; url: string }[] };
};
type Startups = { run_at: string; sources: Record<string, Source>; count: { companies: number }; slots: number; followed: { id: string; name: string; since: string; by: string; page: boolean }[]; companies: Startup[] };

const root = join(process.cwd(), "data");
const read = <T,>(path: string): T | null => (existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : null);
export const startups = read<Startups>(join(root, "startups.json"));
const folder = join(root, "startup");
export const profiles: Profile[] = existsSync(folder) ? readdirSync(folder).filter((f) => f.endsWith(".json")).map((f) => read<Profile>(join(folder, f))!) : [];
export const profileOf = (id: string) => profiles.find((p) => p.id === id);
export const raisedOf = (p: Profile) => (p.record?.raises ?? []).reduce((a, r) => a + r.sold, 0);
/** The newest first, one row for each event of a followed company. */
export const newest = (only: number) => profiles.filter((p) => p.followed).flatMap((p) => p.events.map((e) => ({ ...e, id: p.id, name: p.name }))).sort((a, b) => b.date.localeCompare(a.date)).slice(0, only);
