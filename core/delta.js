// The other half of core/delta.py: the phone keeps the last whole list it got, says which one that is, and gets only what changed since.
const deltaRules = (() => {
  "use strict";

  /** `old` with the patch `p` done to it. Nothing of `old` is changed; what stayed is the same object. */
  function patched(old, p) {
    if (!p) return old;
    if ("v" in p) return p.v;
    if (p.d) {
      const out = { ...old };
      for (const [k, x] of Object.entries(p.d)) out[k] = patched(old[k], x);
      for (const k of p.x ?? []) delete out[k];
      return out;
    }
    const out = [];
    for (const x of p.l) {
      if (Array.isArray(x)) for (let i = x[0]; i < x[0] + x[1]; i++) out.push(old[i]);
      else out.push("v" in x ? x.v : patched(old[x.i], x.p));
    }
    return out;
  }

  /** `read(url, signal)`: the list there, whole, however little of it was sent. A copy, so what the page does to it isn't kept.
   *  null: the reply to a later request is here already, so this one is older than what is shown. Throws when there is none. */
  function reader(fetch) {
    const kept = new Map(), newest = new Map(); // url -> {tag, page} as the server had it; the number of the latest request it replied to
    let n = 0;
    return async (url, signal) => {
      const mine = ++n, base = kept.get(url);
      const r = await fetch(url, { signal, headers: base ? { "X-Gi-Have": base.tag } : {} });
      if (!r.ok) throw new Error();
      let page = base?.page, tag = base?.tag;
      if (r.status !== 204) {
        const body = await r.json(), from = r.headers?.get("X-Gi-Base");
        if (from && from !== base?.tag) { // it was made for another picture than this one: all of it next time
          kept.delete(url);
          throw new Error();
        }
        page = from ? patched(base.page, body) : body;
        tag = r.headers?.get("X-Gi-Tag");
      } else if (!base || r.headers?.get("X-Gi-Tag") !== tag) throw new Error(); // a 204 from anyone else is no reply
      if (mine < (newest.get(url) ?? 0)) return null;
      newest.set(url, mine);
      if (tag) kept.set(url, { tag, page }); else kept.delete(url); // no tag: a server of before this
      return JSON.parse(JSON.stringify(page));
    };
  }
  return { patched, reader };
})();
