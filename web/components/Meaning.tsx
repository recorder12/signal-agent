import { MEANING } from "@/lib/meaning";

/** What a page means: a few sentences in sight, and how it belongs with the other layers behind a line that opens. */
export function Meaning({ id }: { id: keyof typeof MEANING }) {
  const m = MEANING[id];
  return <><p className="meaning">{m.text}</p><details className="when"><summary><u>How it fits with the rest</u></summary>{m.fits.map((t) => <p key={t}>{t}</p>)}</details></>;
}
