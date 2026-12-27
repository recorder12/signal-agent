import { companies } from "@/lib/companies";
import { about, textOf, type Found } from "@/lib/find";

export const dynamic = "force-static";
export const GET = () => Response.json((companies?.companies ?? []).map((c): Found => ({ id: c.id, name: c.name, ticker: c.ticker, does: about(c), layers: c.layers, all: textOf(c) })));
