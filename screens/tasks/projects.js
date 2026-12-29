// The Projects tab, drawn after option A of the mock-up. It only draws: rows come from
// `task-session projects`. The add box and the notice row are the Tasks panel's.
import { div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { run, theme } from "herdr";
import * as lib from "./lib.js";

const toggle = (set, key, cx) => {
  if (!set.delete(key)) set.add(key);
  cx.notify();
};

// text that is also a button
function link(view, id, label, color, onClick) {
  return div().id(id).text_size(12).text_color(color).cursor_pointer().hover((s) => s.text_color(theme().accent))
    .child(label).on_click((_e, cx) => { view.looked(cx); onClick(cx); });
}

function section(name) {
  return div().pt(8).pb(2).text_size(12).font_semibold().text_color(theme().muted).child(name);
}

function item(words, note, action) {
  const t = theme();
  const line = h_flex().gap(8).py(2).text_size(12).child(div().flex_1().min_w(0).child(words))
    .child(div().text_color(t.dim).child(note));
  return action ? line.child(action) : line;
}

// Go or Resume: one command per button, keyed to the row so that a second press does nothing.
function open(view, row, key, args, cx) {
  view.act({ id: key, title: row.name }, "Opening…", args, cx);
}

function details(view, row, key) {
  const t = theme();
  const box = v_flex();
  const tasks = row.kind === "project" ? row.task_list ?? [] : [];
  if (tasks.length) {
    box.child(section("Tasks"));
    for (const task of tasks.slice(0, lib.TASKS_SHOWN)) box.child(item(task.title, lib.taskNote(task)));
    if (tasks.length > lib.TASKS_SHOWN) {
      box.child(div().text_size(12).text_color(t.dim).child(`${tasks.length - lib.TASKS_SHOWN} more, in the Tasks tab`));
    }
  }
  if (row.questions) {
    box.child(section("Questions"));
    row.question_list.forEach((q, i) => box.child(item(lib.clip(q.text, 200), "",
      link(view, `answer-${key}-${i}`, "Answer", t.foreground, (cx) => view.openQuestions(q.task, cx)))));
  }
  box.child(section("Sessions"));
  row.sessions.forEach((s, i) => {
    const words = h_flex().gap(6).child(div().min_w(0).child(lib.clip(s.title, 60)));
    if (s.open) words.child(div().text_color(t.working).child("open now"));
    if (s.elsewhere) words.child(div().text_color(t.dim).child(lib.whereOpen(s)));
    box.child(item(words, lib.when(s.last, new Date()), s.elsewhere ? null : link(view, `session-${key}-${i}`,
      s.open ? "Go" : "Resume", t.foreground, (cx) => open(view, row, key, lib.sessionArgs(s), cx))));
  });
  if (!row.sessions.length) box.child(div().text_size(12).text_color(t.dim).child("None in the last 30 days"));
  if (row.helpers) {
    box.child(div().text_size(12).text_color(t.dim).child(`+ ${row.helpers} helper runs, not listed`));
  }
  return box;
}

function drawRow(view, row) {
  const t = theme();
  const key = lib.rowKey(row);
  const isOpen = view.expanded.has(key);
  const busy = view.busy.get(key);
  const button = lib.rowButton(row);
  const left = row.left_off ? (isOpen ? row.left_off : lib.clip(row.left_off, 140)) : null;
  const box = v_flex().id(`row-${key}`).gap(4).px(8).py(9).border_b(1).border_color(t.border);
  if (isOpen) box.bg(t.surface);
  box.child(h_flex().id(`open-${key}`).gap(8).cursor_pointer()
    .child(div().flex_1().min_w(0).font_semibold().child(`${isOpen ? "▾" : "▸"} ${lib.clip(row.name, 60)}`))
    .child(div().text_size(12).text_color(t.dim).child(lib.when(row.last, new Date())))
    .on_click((_e, cx) => toggle(view.expanded, key, cx)));
  const note = div().text_color(left ? t.foreground : t.dim).child(left ?? "No note of where this was left");
  box.child(left ? note : note.italic());
  const foot = h_flex().gap(8).items_center().text_size(12).text_color(t.dim)
    .child(div().child(lib.rowArea(row)));
  if (row.kind === "project" && row.tasks) foot.child(div().child(`${row.tasks} task${row.tasks > 1 ? "s" : ""}`));
  if (row.questions) {
    foot.child(link(view, `asks-${key}`, `Questions: ${row.questions}`, t.blocked,
      (cx) => view.openQuestions(null, cx)));
  }
  foot.child(div().flex_1()).child(button
    ? view.button(`act-${key}`, button.label, !busy, (cx) => open(view, row, key, button.args, cx), true)
    : div().child(lib.whereOpen(row.sessions[0])));
  box.child(foot);
  if (busy) box.child(div().text_size(12).text_color(t.working).child(busy));
  return isOpen ? box.child(details(view, row, key)) : box;
}

// A session with no project, with Put in…: the projects the list shows, one press each.
function unmatched(view, data, s) {
  const t = theme();
  const picking = view.filing === s.id;
  const busy = view.busy.get(s.id);
  const box = div().px(8).child(item(lib.clip(s.title, 60), lib.when(s.last, new Date()),
    link(view, `putin-${s.id}`, "Put in…", t.foreground, (cx) => {
      view.filing = picking ? null : s.id;
      cx.notify();
    })));
  if (busy) box.child(div().text_size(12).text_color(t.working).child(busy));
  if (!picking) return box;
  const names = data.rows.filter((r) => r.kind === "project").map((r) => r.name).sort((a, b) => a.localeCompare(b));
  return box.child(h_flex().flex_wrap().gap(6).py(4).children(names.map((name) =>
    view.button(`pick-${s.id}-${name}`, name, !busy, (cx) => {
      view.filing = null;
      view.act({ id: s.id, title: lib.clip(s.title, 60) }, "Filing…", ["file", s.id, name], cx);
    }))));
}

export function drawProjects(view, panel, head) {
  const t = theme();
  const data = view.data;
  if (data.tasks_as_of) {
    head.child(div().text_size(12).text_color(t.blocked)
      .child(`Can't reach Hermes. Tasks and questions are ${lib.age(Date.now() - Date.parse(data.tasks_as_of))} old.`));
  }
  const list = v_flex().id("projects").flex_1().min_h(0).overflow_y_scrollbar().px(6).pb(10);
  for (const row of data.rows) list.child(drawRow(view, row));
  const idle = lib.idle(data.idle_one_offs);
  if (idle) {
    list.child(h_flex().flex_wrap().gap(6).px(8).pt(10).text_size(12).text_color(t.dim)
      .child(div().child(`Other tasks: ${idle}`))
      .child(link(view, "show-tasks", "Show in Tasks", t.foreground,
        () => run("layout.select", { stack: "tasks-panel", child: "tasks-tab" }))));
  }
  if (data.unmatched.length) {
    const shown = view.expanded.has("unmatched");
    list.child(div().id("unmatched").px(8).pt(10).text_size(12).text_color(t.muted).cursor_pointer()
      .child(`${shown ? "▾" : "▸"} Sessions with no project: ${data.unmatched.length}`)
      .on_click((_e, cx) => toggle(view.expanded, "unmatched", cx)));
    if (shown) {
      for (const s of data.unmatched) list.child(unmatched(view, data, s));
    }
  }
  return panel.child(head).child(list);
}
