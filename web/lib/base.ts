/** Signal Agent lives under /agents, and the first page of the domain is about its maker. The agents write paths like "/layer-1" into their data, so the site adds the front part itself. */
export const BASE = "/agents";
export const to = (href: string) => (!href.startsWith("/") || href === BASE || href.startsWith(`${BASE}/`) || /\.(pdf|json)$/.test(href) ? href : BASE + (href === "/" ? "" : href.startsWith("/?") || href.startsWith("/#") ? href.slice(1) : href));
/** The path as the rest of the site knows it, without the front part. */
export const inside = (path: string) => (path === BASE ? "/" : path.startsWith(`${BASE}/`) ? path.slice(BASE.length) : path);
