// The box of "Edit views": the switches stand above the saved views, and they and Done are in sight however many views there are.
// Made-up data only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "./mail_harness.mjs";

globalThis.fetch = async () => { throw new Error("no server"); };

test("with 15 views, the switches come first and neither they nor Done scroll", async () => {
  const views = Array.from({ length: 15 }, (_, i) => ({ name: `made-up view ${i + 1}`, what: "plan" }));
  const exec = async (cmd, args) => ({ code: 0, stderr: "", stdout: args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : "" });
  const p = await open(exec, "topics", { views });
  await p.settle();
  p.view.views.shaping.open("edit");
  const scrolls = (node, out = []) => {
    if (typeof node === "object" && node && "overflow_y_scrollbar_" in node) { const walk = (n) => { if (n?.id_) out.push(n.id_); for (const k of n?.kids ?? []) walk(k); }; walk(node); } else for (const k of node?.kids ?? []) scrolls(k, out);
    return out;
  };
  const box = p.find("edit-views"), inside = scrolls(box), ids = p.ids();
  assert.ok(!("overflow_y_scrollbar_" in box), "the whole box doesn't scroll");
  for (const id of [...ids.filter((x) => x?.endsWith("-on")), "cards-on", "sessions-on", "pick-on", "rail-on", "edit-done"]) assert.ok(ids.includes(id) && !inside.includes(id), id);
  assert.ok(inside.includes("delete-14"), "the list of views does");
  assert.ok(ids.indexOf("rail-on") < ids.indexOf("delete-0"), "switches first");
  // A scrolled box takes its height from `h`: with only a `max_h` it is cut off and doesn't move.
  const list = p.find("saved-views");
  assert.ok("h_" in list && !("max_h_" in list), "the list has a height");
  const text = p.text();
  assert.ok(text.indexOf("Switches") >= 0 && text.indexOf("Switches") < text.indexOf("Views on this Mac"));
});
