export type Fact = { n: number; topic: string; text: string; date: string; url: string; state: "seen" | "closed"; kind: "web" | "record" | "signal" };
export type Point = { text: string; facts: number[] };
type Stand = { stance: "invest" | "watch" | "pass"; confidence: "low" | "medium" | "high"; line: string };
export type Partner = { who: string; analyst?: string; model: string; first: Stand & { for: Point[]; against: Point[]; must_be_true: string[]; change_my_mind: string[]; questions: string[] };
  final: Stand & { accept: { point: string; facts: number[] }[]; dispute: { point: string; answer: string; facts: number[] }[]; why: string; changed: boolean } };
export type Memo = { id: string; pick?: { by: string; sector: string }; company: string; name: string; does: string; website: string; stage: { name: string; date: string } | null; written_at: string; facts: Fact[]; missing: string[]; parts: Record<string, Point[]>; partners: Partner[]; agree: boolean;
  check: { sentences: number; removed: number; second_model: boolean; facts_found: number; facts_kept: number }; same: string; ko: Record<string, string> };
export type Listed = { id: string; company: string; name: string; at: string; public: boolean; stances: string[] };
export type Asked = { request: string; status: "writing" | "done" | "failed"; asked: string; message: string; at: string; memo?: string };
