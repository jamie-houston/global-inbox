// The day on the pictures is a made-up one, May 15, 2030; the time of day is the real one. Imported first, it sets this program's clock; CLOCK sets
// a page's, and only once: Overview's pictures follow each other in one window.
const midnight = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime(), now = new Date();
export const CLOCK = `if (!globalThis.madeUpDay) { globalThis.madeUpDay = true; const Real = Date, by = ${new Date(2030, 4, 15).getTime() - midnight(now)};
  globalThis.Date = class extends Real { constructor(...given) { given.length ? super(...given) : super(Real.now() + by); } static now() { return Real.now() + by; } }; }`;
(0, eval)(CLOCK);
