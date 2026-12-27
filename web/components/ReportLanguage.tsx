"use client";
import { useState, type ReactNode } from "react";

/** Both languages are in the page, so a change needs no loading. */
export function ReportLanguage({ en, ko }: { en: ReactNode; ko: ReactNode | null }) {
  const [lang, setLang] = useState("en");
  if (!ko) return <>{en}</>;
  return (
    <>
      <div className="periods language" role="group" aria-label="Language">{[["en", "English"], ["ko", "한국어"]].map(([k, n]) => <button key={k} type="button" aria-pressed={lang === k} onClick={() => setLang(k)}>{n}</button>)}</div>
      <div hidden={lang !== "en"}>{en}</div><div hidden={lang !== "ko"}>{ko}</div>
    </>
  );
}
