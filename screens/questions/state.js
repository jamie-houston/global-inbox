// Adapted from herdr-agent-ask 0.3.5 by sachin-philip (MIT, see LICENSE beside this file):
// mods/tabs-asks/state.js. Changed: its own shared keys, no config file, no decisions log.
import { shared, setShared, terminals } from "herdr";

export const KEY = "questions.live"; // questions sessions are asking now
export const STORED = "questions.stored"; // what `task-session questions` last said
export const COUNT = "questions.count";
export const MAX_ASKS = 60;
export const KEEP_MS = 24 * 3600 * 1000;

// Claude Code's AskUserQuestion with several questions draws a tab bar over the dialog:
// "←  ☐ Focus  ☐ Skill doctor  ✔ Submit  →". Its status report names only the first, so a number
// key plus Enter could answer the next one. No key is pressed while that bar is up.
const TABBAR = /^\s*←\s+(.*[☐☒].*?)\s+→\s*$/;
export function wizardOn(text) {
  const lines = (text ?? "").replace(/\r/g, "").split("\n").slice(-40);
  for (let i = lines.length - 1; i >= 0; i--) {
    const m = TABBAR.exec(lines[i]);
    if (m) return m[1].split(/\s{2,}/).map((s) => s.trim().replace(/^[☐☒]\s*/, "")).filter((s) => s && !/^✔/.test(s));
  }
  return null;
}
// The person said no to the dialog in the terminal: not an answer, whatever the status says.
export function declinedOn(text) {
  const lines = (text ?? "").replace(/\r/g, "").split("\n");
  let start = Math.max(0, lines.length - 15);
  for (let i = lines.length - 1; i >= 0; i--) if (/^❯\s+\S/.test(lines[i]) && !/^❯\s*\d{1,2}\.\s/.test(lines[i])) { start = i; break; }
  return /User declined to answer|doesn't want to proceed|Request interrupted|Interrupted ·/.test(lines.slice(start).join("\n"));
}

export function readState() {
  const s = shared(KEY);
  return s && Array.isArray(s.asks) ? s : { asks: [] };
}

// Read, change, write. Writes only when something changed so mods don't re-render for nothing.
export function update(fn) {
  const before = JSON.stringify(readState());
  const s = JSON.parse(before);
  const out = fn(s);
  if (JSON.stringify(s) !== before) setShared(KEY, s);
  return out;
}

export function hash(s) {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return (h >>> 0).toString(36);
}

export function statusOf(t) {
  return typeof t?.status === "string" ? t.status : t?.status?.state ?? null;
}
export function reportOf(t) {
  if (t?.report && typeof t.report === "object") return t.report;
  return typeof t?.status === "object" && t.status ? t.status : null;
}
export function msgOf(t) { return reportOf(t)?.msg ?? ""; }

export function liveTerminal(address) {
  return terminals().find((t) => t.address === address && t.state === "live") ?? null;
}

// The agent still sits at the same dialog it did when the card was made.
export function stillAsking(ask) {
  const t = liveTerminal(ask.address);
  return Boolean(t) && statusOf(t) === "blocked" && msgOf(t) === ask.msg;
}

// A prose question (or a turn stopped on an error) is open while the agent sits on that turn.
export function stillIdle(ask) {
  const t = liveTerminal(ask.address);
  const st = statusOf(t);
  return Boolean(t) && (st === "idle" || st === "done" || (Boolean(ask.stopped) && st === "error")) && (t.turn ?? 0) === (ask.turn ?? 0);
}

// The sidebar's name for an agent: a named tab, else what the terminal says, else the program.
export function agentName(a, t) {
  if (!a) return t?.name || t?.address || "agent";
  const tab = a.tab_name ?? "";
  if (tab && !/^\d+$/.test(tab)) return tab;
  const title = (a.title ?? "").replace(/^[^\p{L}\p{N}]+/u, "").trim();
  if (title && title !== a.program?.name && !/^[~/]/.test(title)) return title;
  return a.program?.name || tab || a.address;
}
