// The Email panel's own: where its server is. What it shows is in groups.js, a link to Overview's mail-lib.js (one copy of the grouping
// and the words; a name that sorts before this file's, as an install saves them in that order).
export * from "./groups.js";

// Where the server is, is `dashboard` in this Mac's settings, as in Overview. Nothing is built in.
export const SETTINGS = ".config/gi/settings.json";
export const NO_SERVER = `no \`dashboard\` in ~/${SETTINGS} (or it doesn't read)`;
export function dashboard(text) {
  try { const v = JSON.parse(text)?.dashboard; return typeof v === "string" && v.replace(/\/+$/, "") || null; } catch (e) { return null; }
}
export const page = (base) => `${base}/review.html?kind=email`;
