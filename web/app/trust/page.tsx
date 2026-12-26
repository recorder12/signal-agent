import type { Metadata } from "next";

export const metadata: Metadata = { title: "How it checks itself" };

const TAGS = [
  ["Agreed", "Gemini and Claude reached the same answer without seeing each other's."],
  ["Agreed after debate", "They disagreed, read each other's reasons once, then reached the same answer."],
  ["Disputed", "They still disagree. Both answers are shown, with a third opinion from a stronger Claude model."],
  ["Not cross-checked", "Only Gemini answered, because the monthly budget was used up or Claude was unavailable."],
];

export default function Trust() {
  return (
    <>
      <section className="lead">
        <h1>No model is trusted on its word.</h1>
        <p>The checking engine is built and tested. It starts working on live data when Layer A begins running.</p>
      </section>
      <section><h2>What each tag means</h2>
        <dl className="tags">{TAGS.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}</dl>
      </section>
      <section><h2>What code checks, not a model</h2>
        <ul className="plain">
          <li><b>Quotes.</b> A quote must appear in the source text. If it does not, the claim loses its support.</li>
          <li><b>Confirmation.</b> A signal is Confirmed only when both models agree and at least three different kinds of source show it.</li>
          <li><b>Failures.</b> A source that cannot be reached is reported as an error. It is never read as a rise or a fall.</li>
          <li><b>Spending.</b> The highest possible price of each Claude call is reserved before the call. Above $20 in a month, Claude is not called and results are tagged Not cross-checked.</li>
        </ul>
      </section>
      <section><h2>What this cannot do</h2>
        <p>Two models can be wrong in the same way. Agreement makes a signal worth a closer look. It does not make it true.</p>
      </section>
    </>
  );
}
