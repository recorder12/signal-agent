import { GuideTable } from "@/components/Guide";

export const metadata = { title: "How to read the sources" };

export default function Page() {
  return (
    <>
      <section className="lead">
        <h1>How to read the sources</h1>
        <p>The sources do not speak about the same moment. A patent published today shows a decision from about 18 months ago. A company filing shows this week.</p>
      </section>
      <section><GuideTable /></section>
      <section><h2>Reading them together</h2>
        <ul className="plain">
          <li><b>Rising in patents and papers:</b> companies chose it some time ago, and researchers are still adding to it.</li>
          <li><b>Rising in papers only:</b> it may be early, or it may stay in research.</li>
          <li><b>Rising in patents only:</b> companies may be past the research stage, or one company may be protecting its own plan.</li>
          <li><b>Followed by money and hiring:</b> someone is paying for it now. This is stronger than a rise in one source.</li>
        </ul>
        <p className="note">These are ways to read the data, not rules. Every one of them can be wrong in a single case.</p>
      </section>
    </>
  );
}
