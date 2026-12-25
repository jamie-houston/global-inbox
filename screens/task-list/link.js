// Cmd-click (Ctrl-click) on a card's link in a terminal: Overview comes to the front (the column, where the layout has it)
// with that card. The link is the
// phone page's address with the card's name after `#`; `task-session ask` and `answers` print it. This only leaves the name for the tab,
// which asks `task-session linked` about it. "pass" lets the next handler, then Herdr's own opener, have it: the page then opens.
import { home, layout, panes, readTextFile, run, setShared } from "herdr";
import { LINK, SETTINGS, columnOf, linkName, setting } from "./lib.js";

export async function handleLink({ link }) {
  const name = linkName(link.raw);
  if (!name) return "pass";
  try {
    const page = setting(await readTextFile(`${home()}/${SETTINGS}`), "page"); // mod.json takes any address with `#`
    if (!page || !link.raw.startsWith(`${page}/#`)) return "pass";
    const block = columnOf(layout()), own = !block && panes().find((p) => p.mod === "task-list");
    setShared(LINK, { name, at: Date.now(), opened: !block && !own });
    if (block) run("layout.show", { id: block });
    else if (own) run("tab.select", { id: own.tab });
    else run("tab.new", { name: "Overview", mod: "task-list" });
  } catch (e) {
    return "pass"; // an error here would stop the click with a toast; the page loses nothing
  }
  return "handled";
}
