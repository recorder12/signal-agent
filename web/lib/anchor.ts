/** The address of one row, such as "topic-gemini-neon". The first page and the layer page must build it the same way. */
export const anchor = (kind: "judged" | "word" | "topic" | "sector" | "short", name: string) => `${kind}-${name.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "")}`;
