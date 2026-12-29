import type { Metadata } from "next";

export const metadata: Metadata = { title: "How it checks itself" };

const TAGS = [
  ["Agreed", "Gemini and Claude reached the same answer without seeing each other's."],
  ["Agreed after debate", "They disagreed, read each other's reasons once, then reached the same answer."],
  ["Disputed", "They still disagree. Both answers are shown, with a third opinion from a stronger Claude model."],
  ["No supported reason", "Both gave the same answer, but no written reason held up against the evidence. The verdict is withdrawn."],
  ["No verified quote", "Both gave the same answer, but a quote they used is not in the source text. The claim is not accepted."],
  ["Not cross-checked", "Only one model answered, because the other had used up its monthly budget or was unavailable."],
];

export default function Trust() {
  return (
    <>
      <section className="lead">
        <h1>No model is trusted on its word.</h1>
        <p>Two models judge each theme separately, and code checks their work.</p>
      </section>
      <section><h2>What each tag means</h2>
        <dl className="tags">{TAGS.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}</dl>
      </section>
      <section><h2>What code checks, not a model</h2>
        <ul className="plain">
          <li><b>Quotes.</b> A quote must appear in the source text. If it does not, the claim loses its support.</li>
          <li><b>Confirmation.</b> A signal is Confirmed only when both models agree and at least three different kinds of source show it.</li>
          <li><b>Reports.</b> Every number in a weekly report must be in the data. A sentence with any other number is removed. Gemini then checks what Claude wrote, sentence by sentence.</li>
          <li><b>Failures.</b> A source that cannot be reached is reported as an error. It is never read as a rise or a fall.</li>
          <li><b>Spending.</b> The highest possible price of each call is reserved before the call. Claude stops at $25 a month and Gemini at $20. When one has stopped, results are tagged Not cross-checked.</li>
        </ul>
      </section>
      <section><h2>What this cannot do</h2>
        <p>Two models can be wrong in the same way. Agreement makes a signal worth a closer look. It does not make it true.</p>
      </section>
    </>
  );
}
