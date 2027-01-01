// Signal Agent moved from / to /agents on January 1, 2027. Old links, such as those in memos and letters, must keep working.
const moved = ["layer-1", "layer-2", "layer-3", "layer-4", "picks", "memos", "memo", "search", "supervisor", "activity", "guide", "trust", "admin"];

export default {
  redirects: async () => [
    ...moved.map((p) => ({ source: `/${p}/:rest*`, destination: `/agents/${p}/:rest*`, permanent: true })),
    { source: "/reports", destination: "/agents/reports", permanent: true },
    // The PDF files stay at /reports, so only names without a dot move.
    { source: "/reports/:id([^.]+)", destination: "/agents/reports/:id", permanent: true },
  ],
};
