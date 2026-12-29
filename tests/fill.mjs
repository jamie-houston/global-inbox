// Made-up data has no buttons of its own: here `core/buttons.py` gives each thing its own, as `task-session` and `gi` do before a screen gets it.
import { execFileSync } from "node:child_process";
import { closeSync, mkdtempSync, openSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";

const CODE = `import json, sys
sys.path.insert(0, sys.argv[1])
from core import buttons
alone = sys.argv[2] == "alone"
def give(kind, x, **more):
    x.setdefault("buttons", buttons.of(kind, {**x, **more}, alone))
def task(t, column, acts=None):
    acts = t.get("actions") or acts or []
    give("task", t, state=column, asleep=bool(t.get("asleep")), session="go" in acts, yours="off" in acts or column == "doing" and "go" not in acts, held=column == "doing", pause="pause" in acts or column == "doing" and "go" in acts)
def cards(d):
    for i in d.get("items") or []:
        if i["kind"] in ("task", "step"):
            task(i, "todo")
        if i["kind"] in ("question", "plan", "unanswered", "waits"):
            give("card", i, **{k: k in i["actions"] for k in ("see", "pics")})
def fill(d):
    if isinstance(d, list):
        for q in d:
            if isinstance(q, dict) and "choices" in q and "number" in q:
                give("card", q, queue=True)
    elif isinstance(d, dict) and "projects" in d and "lines" in d:
        for p in d["projects"]:
            for t in p["topics"]:
                give("topic", t, project=p["project"], asks=t.get("asks") or next(("plan" if c["kind"] == "plan" else "question" for c in t["cards"] if c.get("needs") and c["kind"] != "waits"), None))
        for l in d["lines"]:
            if l["project"]:
                give("project", l)
        cards(d.get("cards") or {})
    elif isinstance(d, dict) and "columns" in d:
        for column, tasks in d["columns"].items():
            for t in tasks if column != "done" else []:
                task(t, column)
    elif isinstance(d, dict) and "items" in d:
        cards(d)
    elif isinstance(d, dict) and "messages" in d:
        for m in [*(d["messages"] or []), *(d.get("finished") or [])]:
            if "session" in m:
                give("message", m, back=m["kind"] == "answer" and m["state"] == "ended" and not m["over"] and bool(m["task"]), old=m["kind"] == "report" and m["id"] not in {x["id"] for x in d.get("finished") or []})
    return d
print(json.dumps([fill(d) for d in json.load(sys.stdin)]))`;
const kept = new Map(); // the same answer is read many times in a test

/** Run this with the words in an open file. `execFileSync` with an `input` of 70,000 characters hangs in about 1 of 30 runs on a busy Mac (Node 22). */
export function fromFile(words, run) {
  const folder = mkdtempSync(`${tmpdir()}/gi-fill-`);
  try {
    writeFileSync(`${folder}/in`, words);
    const given = openSync(`${folder}/in`, "r");
    try { return run(given); } finally { closeSync(given); }
  } finally { rmSync(folder, { recursive: true, force: true }); }
}

/** Each of these, as `task-session` or `gi` answers it, with its buttons. What has some keeps them. */
export const filled = (...all) => fill(all, "");
/** The same on a Mac that has no server. */
export const filledAlone = (...all) => fill(all, "alone");
function fill(all, how) {
  const input = JSON.stringify(all), key = how + input;
  if (!kept.has(key)) kept.set(key, fromFile(input, (given) => execFileSync("python3", ["-B", "-c", CODE, new URL("..", import.meta.url).pathname, how], { stdio: [given, "pipe", "inherit"], maxBuffer: 1 << 28, encoding: "utf8" })));
  return JSON.parse(kept.get(key));
}

const BUTTONS = new Set(["questions", "projects-at-a-glance", "messages", "cards", "board"]);
/** What a stand-in for a program answers, with the buttons. */
export function answered(args, r) {
  if (!BUTTONS.has(args?.[0]) || !r?.stdout) return r;
  try { return { ...r, stdout: JSON.stringify(filled(JSON.parse(r.stdout))[0]) }; } catch (e) { return r; }
}
