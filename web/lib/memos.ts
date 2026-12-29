import "server-only";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { MongoClient } from "mongodb";
import type { Asked, Listed, Memo } from "./memo";

// Memos that the owner made public are files. All others stay in the database, which only the signed-in owner can read.
const folder = join(process.cwd(), "data", "memos");
export const open: Memo[] = existsSync(folder) ? readdirSync(folder).filter((f) => f.endsWith(".json")).map((f) => JSON.parse(readFileSync(join(folder, f), "utf8"))).sort((a: Memo, b: Memo) => b.written_at.localeCompare(a.written_at)) : [];
export const canRead = () => Boolean(process.env.MONGODB_URI?.trim());

type Doc = { _id: string; company?: string; name?: string; at: string; public?: boolean; stances?: string[]; status: string; memo?: string; request?: string; asked?: string; message?: string };
let client: Promise<MongoClient> | null = null;
async function box() {
  client ??= new MongoClient(process.env.MONGODB_URI!.trim(), { serverSelectionTimeoutMS: 8000, maxPoolSize: 3 }).connect().catch((e) => { client = null; throw e; });
  return (await client).db("signal_agent").collection<Doc>("memos");
}
export async function list(): Promise<{ memos: Listed[]; asked: Asked[] }> {
  // A request keeps the number of its memo in the field where a finished memo keeps its text.
  const rows = await (await box()).find({ request: { $exists: true } }).sort({ at: -1 }).limit(10).toArray();
  return {
    memos: (await (await box()).find({ status: "done", company: { $exists: true } }, { projection: { memo: 0 } }).sort({ at: -1 }).limit(200).toArray()).map((d) => ({ id: d._id, company: d.company!, name: d.name!, at: d.at, public: Boolean(d.public), stances: d.stances ?? [] })),
    asked: rows.map((d) => ({ request: d.request!, status: d.status as Asked["status"], asked: d.asked ?? "", message: d.message ?? "", at: d.at, memo: d.memo })),
  };
}
export async function one(id: string): Promise<Memo | null> {
  const d = await (await box()).findOne({ _id: id, status: "done", company: { $exists: true } });
  return d?.memo ? JSON.parse(d.memo) : null;
}
