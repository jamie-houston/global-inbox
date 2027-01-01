// A plan's card that was made again as its note changed, on the phone's page: what was typed on the old one is in the box of the new one. Made-up words only.
import assert from "node:assert/strict";
import { test } from "node:test";
import { LIST, phone } from "./page_fixture.mjs";

const again = (list, more = {}) => {
  const old = list.cards.find((c) => c.id === "c2");
  list.cards = [...list.cards.filter((c) => c.id !== "c2"), { ...old, id: "c3", first: "c2", ...more }];
};
const opened = async () => {
  const list = JSON.parse(JSON.stringify(LIST)), p = await phone({ list });
  return { ...p, list, load: async () => { await p.run("load()"); await p.settle(); }, drafts: () => JSON.parse(p.run("JSON.stringify(drafts)")) };
};

test("words typed on the old card, also on a part of it, are in the new one's own box", async () => {
  const p = await opened();
  p.run(`drafts["w:c2"] = "all of it"; drafts["v:c2:1"] = "not this part"; drafts["w:c1"] = "another card"`);
  again(p.list);
  await p.load();
  assert.deepEqual(p.drafts(), { "w:c1": "another card", "w:c3": "all of it\nnot this part" });
});

test("made again twice while the page slept, they still arrive", async () => {
  const p = await opened();
  p.run(`drafts["w:c2"] = "all of it"`);
  again(p.list, { id: "c4" });
  await p.load();
  assert.deepEqual(p.drafts(), { "w:c4": "all of it" });
});

test("a card that is only gone gives its words to no other", async () => {
  const p = await opened();
  p.run(`drafts["w:c2"] = "all of it"`);
  p.list.cards = p.list.cards.filter((c) => c.id !== "c2");
  await p.load();
  assert.equal(Object.keys(p.drafts()).some((k) => k !== "w:c2"), false);
});

for (const [why, back] of [["changed", true], ["late", false]]) {
  test(`words that were sent and not taken (${why}) ${back ? "come back once" : "don't"}`, async () => {
    const p = await opened();
    p.run(`sentOff.push({ what: "answer", words: "Change: less", typed: ["less"], card: { id: "c2" } })`);
    again(p.list);
    p.list.pressed = [{ card: "c2", do: "answer", text: "Change: less", state: "unused", why }];
    await p.load();
    assert.deepEqual(p.drafts(), back ? { "w:c3": "less" } : {});
    p.run("delete drafts['w:c3']");
    await p.load();
    assert.deepEqual(p.drafts(), {});
  });
}
