// Every box that scrolls can be scrolled. Herdr's `overflow_y_scrollbar()` takes its size from `h` (or from filling its place), not from
// `max_h`: with a most alone it is cut off and never moves. With a most: `overflow_y_scroll()`, which is as tall as what is in it, up to that.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { test } from "node:test";

const screens = new URL("../screens/", import.meta.url).pathname;

test("no box with a scrollbar has only a most for its height", () => {
  let seen = 0;
  for (const file of readdirSync(screens, { recursive: true }).filter((f) => f.endsWith(".js"))) {
    for (const words of readFileSync(screens + file, "utf8").split(/[;\n]/)) {
      const parts = words.split(".overflow_y_scrollbar()");
      parts.slice(0, -1).forEach((before, i) => {
        seen++;
        const box = before.slice(Math.max(0, before.lastIndexOf(".id("))), after = parts[i + 1].split(/\.child/)[0];
        assert.ok(/\.(h|flex_1|size_full|h_full)\(/.test(box) && !/\.max_h\(/.test(box + after), `${file}: ${words.trim().slice(0, 160)}`);
      });
    }
  }
  assert.ok(seen > 15, "it finds the boxes");
});
