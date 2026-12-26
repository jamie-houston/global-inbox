// Cmd-click (Ctrl-click) on a card's link in a terminal: Overview comes to the front (the column, where the layout has it),
// or Details where the setting says so (`opens` in lib.js), with that card. The link is the
// phone page's address with the card's name after `#`; `task-session ask` and `answers` print it. This only leaves the name for the tab,
// which asks `task-session linked` about it. "pass" lets the next handler, then Herdr's own opener, have it: the page then opens.
import { home, layout, layoutOptions, panes, readTextFile, run, setShared, spaces } from "herdr";
import { SETTINGS, linkName, opens, setting } from "./lib.js";

export async function handleLink({ link }) {
  const name = linkName(link.raw);
  if (!name) return "pass";
  try {
    const page = setting(await readTextFile(`${home()}/${SETTINGS}`), "page"); // mod.json takes any address with `#`
    if (!page || !link.raw.startsWith(`${page}/#`)) return "pass";
    const { key, value, commands } = opens({ layout: layout(), options: layoutOptions(), panes: panes(), spaces: spaces() }, { card: name });
    setShared(key, value);
    for (const [command, args] of commands) run(command, args);
  } catch (e) {
    return "pass"; // an error here would stop the click with a toast; the page loses nothing
  }
  return "handled";
}
