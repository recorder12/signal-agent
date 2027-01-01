/** What he did and when, in years. `to` is left out for what he still does. */
export const FROM = 2006;
export const CAREER: { to: string; name: string; text: string; parts: { from: number; to?: number }[] }[] = [
  { to: "study", name: "Physics", text: "Degrees, then thin film research", parts: [{ from: 2006.2, to: 2016.95 }] },
  { to: "now", name: "Investing", text: "My own money, and now T3 Global", parts: [{ from: 2012, to: 2026.25 }, { from: 2026.25 }] },
  { to: "led", name: "Semiconductors", text: "LEDs at Lumens", parts: [{ from: 2016.95, to: 2019.95 }] },
  { to: "code", name: "Software", text: "Koriny, and now Signal Agent", parts: [{ from: 2021.6, to: 2025.4 }, { from: 2026 }] },
  { to: "education", name: "Computer science", text: "M.S. at Georgia Tech", parts: [{ from: 2023.6 }] },
  { to: "nonprofit", name: "Nonprofit leadership", text: "Board Director and CFO, Collegium Musicum NY", parts: [{ from: 2024.6 }] },
];
