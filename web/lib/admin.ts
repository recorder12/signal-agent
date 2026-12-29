import "server-only";
import { createHmac, createHash, randomBytes, scryptSync, timingSafeEqual } from "node:crypto";
import { cookies } from "next/headers";

// The key can only start and read runs. Files are changed by the Admin workflow, which checks every change itself.
const API = process.env.GITHUB_API ?? "https://api.github.com";
const REPO = `${API}/repos/recorder12/signal-agent`;
export const COOKIE = "signal-admin";
// Only tells the page to ask if the owner is signed in, so that visitors cost no request. It opens nothing.
export const HINT = "signal-owner";
const HOURS = 12;
const TRIES = 8, WAIT = 15 * 60_000;

// A space or a line break at the end is easily copied along.
const password = () => (process.env.ADMIN_PASSWORD ?? "").trim();
const token = () => (process.env.GITHUB_ADMIN_TOKEN ?? "").trim();
/** What is still missing in the settings of Vercel. */
export const missing = () => [password().length >= 12 ? "" : "ADMIN_PASSWORD", token() ? "" : "GITHUB_ADMIN_TOKEN"].filter(Boolean);

/** The same for people, with the reason. Without a full setup nobody can sign in, so this tells a stranger nothing useful. */
export const setup = () => [
  password() ? (password().length < 12 ? "ADMIN_PASSWORD is saved, but it is shorter than 12 characters." : "") : "ADMIN_PASSWORD is not saved for Production.",
  token() ? "" : "GITHUB_ADMIN_TOKEN is not saved for Production.",
  !process.env.MONGODB_URI?.trim() ? "MONGODB_URI is not saved for Production." : /^mongodb(\+srv)?:\/\/[^:@/]+:[^@/]+@[^@/]+/.test(process.env.MONGODB_URI.trim()) && !/[<>]/.test(process.env.MONGODB_URI) ? "" : "MONGODB_URI is saved, but it does not have the form mongodb+srv://name:password@address.",
].filter(Boolean);

// A new password makes every old sign-in worthless, because it is part of the key.
let made: { of: string; key: Buffer } | null = null;
const key = () => (made?.of === password() ? made : (made = { of: password(), key: scryptSync(password(), "signal-agent-admin", 32) })).key;
const sign = (text: string) => createHmac("sha256", key()).update(text).digest("base64url");
const same = (a: string, b: string) => timingSafeEqual(createHash("sha256").update(a).digest(), createHash("sha256").update(b).digest());

export const session = () => { const body = `${Date.now() + HOURS * 3600_000}.${randomBytes(9).toString("base64url")}`; return { value: `${body}.${sign(body)}`, maxAge: HOURS * 3600 }; };
export async function signedIn(): Promise<boolean> {
  if (missing().length) return false;
  const [until, id, mark] = ((await cookies()).get(COOKIE)?.value ?? "").split(".");
  return Boolean(until && id && mark) && same(mark, sign(`${until}.${id}`)) && Number(until) > Date.now();
}

const wrong = new Map<string, { n: number; from: number }>();
/** True if the password is right. After eight wrong ones an address has to wait. */
export function enter(given: string, address: string): "yes" | "no" | "wait" {
  const now = Date.now(), seen = wrong.get(address);
  if (seen && now - seen.from < WAIT && seen.n >= TRIES) return "wait";
  if (same(given.trim(), password())) { wrong.delete(address); return "yes"; }
  wrong.set(address, seen && now - seen.from < WAIT ? { n: seen.n + 1, from: seen.from } : { n: 1, from: now });
  if (wrong.size > 5000) wrong.clear();
  return "no";
}

const say = (error: string, status: number) => Response.json({ error }, { status, headers: { "cache-control": "no-store" } });
export { say };
export const give = (data: unknown) => Response.json(data, { headers: { "cache-control": "no-store" } });

/** Refuses a request that did not come from this site itself. */
export function foreign(request: Request): Response | null {
  const origin = request.headers.get("origin");
  try {
    if (origin && new URL(origin).host === request.headers.get("host")) return null;
  } catch { /* not an address */ }
  return say("This request did not come from this site.", 403);
}

/** Runs the work only for the signed-in owner, and turns every failure into a sentence. */
export async function guarded(request: Request, work: () => Promise<Response>): Promise<Response> {
  if (request.method !== "GET") { const no = foreign(request); if (no) return no; }
  if (!(await signedIn())) return say("Sign in again.", 401);
  try { return await work(); } catch (e) { return e instanceof Trouble ? say(e.message, e.status) : say("Something went wrong. Try again.", 500); }
}

export class Trouble extends Error { constructor(message: string, public status = 400) { super(message); } }

export async function github(path: string, init: { method?: string; body?: unknown; raw?: boolean } = {}): Promise<Response> {
  let r: Response;
  try {
    r = await fetch(REPO + path, {
      method: init.method ?? "GET", cache: "no-store", signal: AbortSignal.timeout(20_000), body: init.body ? JSON.stringify(init.body) : undefined,
      headers: { authorization: `Bearer ${token()}`, accept: init.raw ? "application/vnd.github.raw+json" : "application/vnd.github+json", "x-github-api-version": "2022-11-28", "user-agent": "signal-agent-admin", ...(init.body ? { "content-type": "application/json" } : {}) },
    });
  } catch { throw new Trouble("GitHub did not answer. Try again.", 502); }
  if (r.status === 401) throw new Trouble("GitHub refused the key. It may have expired. Make a new one and save it in Vercel as GITHUB_ADMIN_TOKEN.", 502);
  if (r.status === 403) throw new Trouble("The GitHub key may not do this. It needs “Actions: Read and write” for this repository.", 502);
  if (r.status === 404) throw new Trouble("GitHub did not find this.", 404);
  if (!r.ok) throw new Trouble(`GitHub refused this (${r.status}).`, 502);
  return r;
}
export const file = async (path: string, ref = "main") => (await github(`/contents/${path}?ref=${ref}`, { raw: true })).text();
export const newRequest = () => `r${randomBytes(8).toString("hex")}`;
export const dispatch = (workflow: string, inputs: Record<string, string> = {}) => github(`/actions/workflows/${workflow}/dispatches`, { method: "POST", body: { ref: "main", inputs } });
