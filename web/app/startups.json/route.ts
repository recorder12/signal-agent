import { startups } from "@/lib/startups";

export const dynamic = "force-static";
export const GET = () => Response.json(startups?.companies ?? []);
