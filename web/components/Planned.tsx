import { LAYERS } from "@/lib/layers";

export function Planned({ n }: { n: number }) {
  const l = LAYERS.find((x) => x.n === n)!;
  return (
    <section className="lead"><h1>{l.name}</h1><p>{l.what}</p><p><b>Not running yet.</b> Results will appear here after its first run.</p></section>
  );
}
