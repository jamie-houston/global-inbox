// The page for this Mac's own browsers, at the foot of Projects: the two buttons that are only here. `task-session local-page` does what they say (core/local_page.py);
// without the setting `local_page` there is nothing to see.
import { div } from "gpui-kit";
import { h_flex } from "gpui-base";
import { theme } from "herdr";
import * as lib from "./lib.js";

export class InBrowser {
  constructor(view) {
    this.view = view;
    this.on = false; // read with the other settings, before each reading of the lists
    this.busy = false;
    this.said = null; // what the last press came to: [words, it failed]
  }

  press(what, cx) {
    if (this.busy) return;
    [this.busy, this.said] = [true, null];
    cx.spawn(async (cx) => {
      try {
        const r = await this.view.session(["local-page", what]), words = lib.plain((r.stderr || r.stdout).trim(), false);
        this.said = [words || "Done.", r.code !== 0];
      } catch (e) {
        this.said = [lib.plain(String(e.message ?? e), false), true];
      }
      this.busy = false;
      cx.notify();
    });
  }

  foot(box) {
    if (!this.on) return;
    const t = theme(), press = (what, words) => this.view.button(`browser-${what}`, words, (cx) => this.press(what, cx));
    this.view.topics.head(box, "In your browser");
    box.child(h_flex().gap(6).flex_wrap().px(10).py(2).child(press("open", this.busy ? "Working…" : "Open in the browser")).child(press("forget", "Forget all browsers")));
    if (this.said) box.child(div().px(10).py(2).w_full().min_w(0).text_size(12).text_color(this.said[1] ? t.blocked : t.dim).child(this.said[0]));
  }
}
