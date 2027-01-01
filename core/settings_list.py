"""Every setting of ~/.config/gi/settings.json, what an update brought of them, and the few that a press on the screen may write.

A name the code reads and this list lacks fails `tests/test_settings_list.py`. What was seen (names and built-in defaults, never a value of the
person's) is in one file beside the other state; its first reading fills it and asks nothing. After an update, a new name and a changed default are
told until they are chosen, and a value the person set is left alone.

Writing: only what has `screen`, only one of its values, as one line more in the file, whole or not at all. Never over a name that is in it, never a
file that doesn't read or is read-only, never for an AI session. Never anything that runs a program, names a folder or a server, or widens what an agent may see or do."""
import contextlib
import fcntl
import json
import os
import re
import stat
import sys
import tempfile

from adapters import news_mac, person

ID = "mac-settings-new"  # the line, on the Mac's screen
ONE = "mac-setting-"  # before a setting's name: a press on that one
SWITCH = ((False, "Off"), (True, "On"))


def _(name, what, kind, default=None, holds="not set", where="both", add='"..."', values=(), note=""):
    """`default`: the built-in value, compared after an update. `holds`: what holds without it, in words. `where`: "both", or only a Mac with a
    "server", or only one "alone". `values` [(value, label)]: the screen may write these; None writes nothing. Else `add` is what to put in."""
    return {"name": name, "what": what, "kind": kind, "default": default, "holds": holds, "where": where, "screen": bool(values),
            "values": list(values), "add": "" if values else f'"{name}": {add}', "note": note}


SETTINGS = (
    _("me", "What you are called in messages and in the record.", "text", "me", "“the user”", add='"sam"'),
    _("machine", "What this computer is called in the record.", "text", "here", "“here”"),
    _("agent", "Which agent gets a task that names none.", "program", holds="the usual one", add='"NAME"'),
    _("session_agent", "Which agent a session is started with.", "program", holds="the usual one", add='"NAME"'),
    _("launcher", "Your own program that starts sessions.", "program", holds="the one that comes with Overview", add='"/full/path/to/a/program"'),
    _("sources", "Programs that say what is in your lists elsewhere.", "program", holds="nothing is asked anywhere", add="{...}"),
    _("jobs", "Your own launchd jobs, shown in Jobs.", "program", holds="none are shown", add="{...}"),
    _("shared", "Places whose shared jobs can be added: a name and a repo address.", "server", holds="no shared job is read", add="{...}"),
    _("routes", "Where `gi` reads which agent and model a task gets.", "path", holds="the usual ones"),
    _("may_go", "Your own check of what may go to another computer.", "program", holds="none"),
    _("repos", "The code `gi`'s tasks may work in.", "folder", {}, "none", add="{...}"),
    _("cleared", "Agents that may get real tasks.", "widens", [], "only the usual one", add='["NAME"]'),
    _("private", "Guard the folder `private` in your notes.", "widens", False, "off", add="true"),
    _("project_servers", "Your MCP servers that a project's sessions get too.", "widens", holds="none", add='{"LABEL": "NAME"}'),
    _("front_desk", "What your front desk is called; what takes work is typed to it.", "widens", holds="no front desk", add='"desk"'),
    _("vault", "Your notes folder.", "folder", add='"FOLDER"'),
    _("repos_folder", "The folder your code is in.", "folder", add='"FOLDER"'),
    _("repo", "Where Overview's own code is kept.", "folder"),
    _("project_folders", "The folders of your notes in which projects are looked for.", "folder", holds="areas and resources", where="alone",
      add='["projects"]'),
    _("server", "The server, and where its scripts are.", "server", holds="no server", where="server", add='{"hosts": [...], "scripts": "..."}'),
    _("dashboard", "The address of the server's dashboard.", "server", where="server"),
    _("page", "The address of the phone's page.", "server", where="server"),
    _("hub", "Where the record of `gi` is shared.", "server", where="server", add="{...}"),
    _("store", "The task list `gi` takes tasks from.", "server", where="server", add="{...}"),
    _("waits", "A file that says what waits, for whatever sends your pushes.", "path", where="server"),
    _("ask", "The one person outside who may be asked.", "widens", holds="nobody can be asked", where="server", add="{...}"),
    _("page_title", "What the browser calls the phone's page.", "text", holds="the usual name", where="server"),
    _("unusual_weeks", "Weeks that `cost-facts` never compares with.", "text", where="server", add='"none"'),
    _("tasks", "Overview's task list on a Mac without a server.", "choice", holds="off", where="alone", values=((None, "Off"), ("local", "On this Mac")),
      note="Changes where your tasks are kept: a file on this Mac, which your sessions are shown too. It needs the source “local” in the same file first."),
    _("news", "What a job looks at for news, and asks you about: a name for each look.", "widens", holds="no job looks for news", where="alone",
      add='{"for-work": {"file": "for-work.md"}}', note="Run install.sh again afterwards, so that it looks every ten minutes."),
    _("local_page", "A page in this Mac's own browsers, to answer from.", "switch", False, "off", where="alone", values=SWITCH,
      note="Opens a port on this Mac, for this Mac only."),
)


# --- what was seen -----------------------------------------------------------------------------------------------------------------------

def _reader():
    """`core/settings.py`, imported where it is used: the server has this list with `gi` and no reader of a Mac's settings."""
    from core import settings
    return settings


def state_file():
    return f"{news_mac.made()}/settings-seen.json"


def _given():
    """The settings as the file has them, or None: it doesn't read."""
    try:
        with open(_reader().file(), "rb") as f:
            return _read(f.read())
    except (OSError, ValueError):
        return None


def _read(data):
    def once(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("a name twice")  # writing it again would drop one of them
        return dict(pairs)

    given = json.loads(data.decode("utf-8"), object_pairs_hook=once)
    if not isinstance(given, dict):
        raise ValueError("no settings in it")
    return given


@contextlib.contextmanager
def _kept():
    """{"seen": {name: default}, "off": {name: default}} to change, or None for `seen` before the first time; written only if it changed."""
    os.makedirs(news_mac.made(), exist_ok=True)
    with open(f"{news_mac.made()}/settings.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            with open(state_file(), "rb") as f:
                got = json.load(f)
            kept = {"seen": dict(got["seen"]), "off": dict(got.get("off") or {})}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            got, kept = None, {"seen": None, "off": {}}
        yield kept
        if kept["seen"] is not None and kept != got:
            new = f"{state_file()}.new"
            with open(new, "w", encoding="utf-8") as f:
                json.dump(kept, f, indent=2)
            os.replace(new, state_file())


def _applies(entry, given):
    alone = not any(name in given for name in _reader().AWAY)
    return entry["where"] == "both" or entry["where"] == ("alone" if alone else "server")


def _look(given, kept):
    """[(entry, "new" or "changed", the default before)]; what the person set, and the first look, are only noted."""
    if kept["seen"] is None:
        kept["seen"] = {s["name"]: s["default"] for s in SETTINGS}
        return []
    seen, out = kept["seen"], []
    for s in SETTINGS:
        name = s["name"]
        if name in given:
            seen[name] = s["default"]
        elif _applies(s, given) and (name not in seen or seen[name] != s["default"]):
            out.append((s, "changed" if name in seen else "new", seen.get(name)))
    return out


def _pending():
    """(what is to be told, what was put off); nothing where the settings don't read or the state can't be kept."""
    given = _given()
    if given is None:
        return [], {}
    try:
        with _kept() as kept:
            return _look(given, kept), kept["off"]
    except OSError:
        return [], {}


def fill():
    """The first look, at an install: so what a later update brings is told, also before Overview was ever opened."""
    _pending()


def _words(value):
    if isinstance(value, bool):
        return "on" if value else "off"
    return "nothing" if value in (None, [], {}) else str(value)


def fresh():
    """What an update brought, for the top of the Settings screen. Of a value the person has, nothing: one with a value isn't here."""
    where = _reader().file()
    home = os.path.expanduser("~")
    where = "~" + where[len(home):] if where.startswith(home + "/") else where
    return [{"name": s["name"], "what": s["what"], "head": head, "was": _words(was) if head == "changed" else None,
             "now": _words(s["default"]) if head == "changed" else s["holds"], "note": s["note"],
             "choices": [{"value": v, "label": label, "on": v == s["default"]} for v, label in s["values"]],
             "add": "" if s["screen"] else f"To set it, put {s['add']} in {where}"}
            for s, head, was in _pending()[0]]


# --- the line ----------------------------------------------------------------------------------------------------------------------------

def _count(found):
    n = len(found)
    kinds = {head for _, head, _ in found}
    if kinds == {"new"}:
        return f"{n} new setting{'' if n == 1 else 's'}"
    if kinds == {"changed"}:
        return "1 setting has a new default" if n == 1 else f"{n} settings have new defaults"
    return f"{n} new or changed settings"


def _to_tell():
    """All that is pending, or nothing if each of them was put off already."""
    found, off = _pending()
    return found if any(s["name"] not in off or off[s["name"]] != s["default"] for s, _, _ in found) else []


def line():
    """The line of its own on Overview, or None: nothing to tell, or put off."""
    if sys.platform != "darwin":
        return None
    found = _to_tell()
    if not found:
        return None
    said = f"{found[0][0]['what'].rstrip('.')}{f', and {len(found) - 1} more' if len(found) > 1 else ''}"
    return news_mac.told("settings", _count(found), said, act=[["choose", "Choose"], ["later", "Put off"]], off=False) | {"id": ID}


def with_line(news):
    """The one line Overview shows: after an update it says the settings too; any other news of a version comes first."""
    if news is None:
        return line()
    if news.get("state") != "done":
        return news
    found = _to_tell()
    if not found:
        return news
    return {**news, "head": f"Updated. {_count(found)}", "act": [["choose", "Choose"], *news.get("act", [])]}


# --- a press -----------------------------------------------------------------------------------------------------------------------------

def _same(a, b):
    return type(a) is type(b) and a == b  # 1 is not true


def _added(text, given, name, value):
    """The file's text with this one line more, and every other letter of it as it was."""
    end = text.rstrip()[:-1].rstrip()  # up to the last value
    line, new = f"{json.dumps(name)}: {json.dumps(value)}", "\r\n" if "\r\n" in text else "\n"
    if not given:
        return f"{end}{new}  {line}{new}}}{text[len(text.rstrip()):]}"
    lines = re.match(r'\s*\{\s*?\n([ \t]*)"', text)  # a name to a line, this far in
    return f"{end},{f'{new}{lines[1]}' if lines else ' '}{line}{text[len(end):]}"


def _write(entry, value):
    """Add the one line to the person's file: whole or not at all. A name that is in it is theirs and never written over. Why not, or None."""
    path = os.path.realpath(_reader().file())  # a link stays a link
    try:
        with open(path, "rb") as f:
            before = f.read()
        given = _read(before)
        mode = stat.S_IMODE(os.stat(path).st_mode)
    except (OSError, ValueError):
        return "your settings file doesn't read, so it isn't written"
    name = entry["name"]
    if name in given:
        return f"`{name}` changed since it was shown"
    if not _applies(entry, given):
        return "that can't be chosen here"
    if value is None:
        return None  # what holds without the line
    return _put(path, mode, before, _added(before.decode("utf-8"), given, name, value), {**given, name: value})


def _members(text, at):
    """([(name, where it starts, where its value starts, where that ends)], where the closing brace is) of the object that opens at `at`."""
    read, blank, out = json.JSONDecoder().raw_decode, lambda i: re.compile(r"\s*").match(text, i).end(), []
    i = blank(at + 1)
    while text[i] != "}":
        name, end = read(text, i)
        start = blank(blank(end) + 1)
        end = read(text, start)[1]
        out.append((name, i, start, end))
        i = blank(end)
        if text[i] == ",":
            i = blank(i + 1)
    return out, i


def put_job(file, label, value):
    """Put one job in `jobs` of the settings `file`, or take it out (`value` None); every other letter stays. Why not, or None."""
    path = os.path.realpath(file)
    with _kept():  # as a press: one writer at a time
        try:
            with open(path, "rb") as f:
                before = f.read()
            given = _read(before)
            mode = stat.S_IMODE(os.stat(path).st_mode)
        except (OSError, ValueError):
            return "your settings file doesn't read, so it isn't written"
        text, jobs = before.decode("utf-8"), given.get("jobs", {})
        if not isinstance(jobs, dict):
            return "`jobs` in your settings is wrong"
        if value is None and label not in jobs:
            return None
        if "jobs" not in given:
            return _put(path, mode, before, _added(text, given, "jobs", {label: value}), {**given, "jobs": {label: value}})
        start, end = next((start, end) for name, _, start, end in _members(text, text.index("{"))[0] if name == "jobs")
        rows = _members(text, start)[0]
        at = next((i for i, row in enumerate(rows) if row[0] == label), None)
        after = {k: v for k, v in jobs.items() if k != label} if value is None else {**jobs, label: value}
        if value is None:
            cut = (rows[at - 1][3], rows[at][3]) if at else (rows[0][1], rows[1][1]) if len(rows) > 1 else (start + 1, end - 1)
            text = text[:cut[0]] + text[cut[1]:]
        elif at is not None:
            text = text[:rows[at][2]] + json.dumps(value) + text[rows[at][3]:]
        else:
            text = text[:start] + _added(text[start:end], jobs, label, value) + text[end:]
        return _put(path, mode, before, text, {**given, "jobs": after})


def _put(path, mode, before, text, wanted):
    """The file with `text`, if that says `wanted` and the file still is `before`: whole or not at all. Why not, or None."""
    if not os.access(path, os.W_OK):
        return "your settings file is read-only"
    new = None
    try:
        after = text.encode("utf-8")
        if _read(after) != wanted:
            return "your settings couldn't be written"
        fd, new = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".settings-")
        with os.fdopen(fd, "wb") as f:
            os.fchmod(f.fileno(), mode)
            f.write(after)
            f.flush()
            os.fsync(f.fileno())
        with open(path, "rb") as f:
            if f.read() != before:
                return "your settings changed just now"
        os.replace(new, path)
    except (OSError, ValueError):
        return "your settings couldn't be written"
    finally:
        if new and os.path.lexists(new):
            os.remove(new)


def press(ident, do):
    """(code, what to say). `ID` with "later"; `ONE` + name with "got", or with `[null, the value chosen]` as JSON: it was shown as not set."""
    if person.agent():
        return 403, "Only you can press this."
    entry = next((s for s in SETTINGS if ident == ONE + s["name"]), None)
    later = ident == ID and do == "later"
    if not entry and not later:
        return 409, "Not done: there is no such button here."
    value = None
    if entry and do != "got":
        try:
            shown, value = json.loads(do)
        except (ValueError, TypeError):
            return 409, "Not done: there is no such button here."
        if shown is not None or not any(_same(value, v) for v, _ in entry["values"]):
            return 409, "Not done: that can't be chosen here."
    said = "Put off" if later else "OK"
    try:
        with _kept() as kept:  # one press at a time
            if later:
                kept["off"].update({s["name"]: s["default"] for s, _, _ in _look(_given() or {}, kept)})
                return 200, said
            if do != "got":
                why = _write(entry, value)
                if why:
                    return 409, f"Not done: {why}."
                said = "OK" if value is None else "Saved"
            if kept["seen"] is not None:
                kept["seen"][entry["name"]] = entry["default"]
    except OSError:
        if said != "Saved":  # a line that is in the file is not asked about again
            return 409, f"Not done: {news_mac.made()} can't be written."
    return 200, said
