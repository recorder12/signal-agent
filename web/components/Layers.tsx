import { LAYERS } from "@/lib/layers";

/** Four cells, one for each layer. A filled cell means that the layer names it. */
export function Cells({ on }: { on: number[] }) {
  return <span className="cells" role="img" aria-label={`Layers: ${LAYERS.filter((l) => on.includes(l.n)).map((l) => `${l.n} ${l.name}`).join(", ")}`} title={LAYERS.filter((l) => on.includes(l.n)).map((l) => `${l.n} ${l.name}`).join(", ")}>{LAYERS.map((l) => <i key={l.n} className={on.includes(l.n) ? "on" : ""}>{l.n}</i>)}</span>;
}
