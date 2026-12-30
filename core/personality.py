"""How the front desk talks: the ready ones in share/personalities/, one small file each, and the person's own, personality.md in the settings'
folder. What is in that file is what counts; with none that can be used it is DEFAULT. `always.md` follows whatever is picked."""
import datetime
import os
import sys

from core import settings

NAMES, DEFAULT = ("plain", "warm", "dry", "short"), "dry"
SAMPLES = "\n## Sounds like\n"
MOST = 100_000  # bytes: it is handed on as one argument, and a longer one could keep the desk from starting


def short(path):
    home = os.path.expanduser("~")
    return f"~{path[len(home):]}" if path.startswith(f"{home}/") else path


def file():
    return f"{os.path.dirname(settings.file())}/personality.md"


def shared(root, name):
    with open(f"{root}/share/personalities/{name}.md", encoding="utf-8") as f:
        return f.read()


def ready(root, name):
    """(its tone, how it sounds)"""
    tone, _, samples = shared(root, name).partition(SAMPLES)
    return tone.strip(), samples.strip()


def words(path):
    """(the text in this file, None), or (None, why it can't be used); with no file there is nothing to say."""
    try:
        with open(path, "rb") as f:
            data = f.read(MOST + 1)
        if len(data) > MOST:
            return None, "is too long"
        text = data.decode().strip()
    except FileNotFoundError:
        return None, None
    except (OSError, UnicodeDecodeError):
        return None, "can't be read"
    return (text, None) if text else (None, "is empty")


def on(root):
    """(the name of the ready one that counts, or None for the person's own words; those words or that tone)"""
    text, why = words(file())
    if why:
        print(f"task-session: {short(file())} {why}, so the front desk talks {DEFAULT.capitalize()}", file=sys.stderr)
    if text is None:
        return DEFAULT, ready(root, DEFAULT)[0]
    return next((n for n in NAMES if ready(root, n)[0] == text), None), text


def listing(root, soul):
    now = on(root)[0]
    out = [] if now else [f"Your own text in {short(file())} is on.", ""]
    for name in NAMES:
        out += [name.capitalize() + (" (on)" if name == now and not soul else ""), *(f"  {line}" for line in ready(root, name)[1].splitlines()), ""]
    if soul:
        out.append(f"None of these is on: your own {short(soul)} counts, for as long as it is there.")
    else:
        out.append(f"Pick one: task-session personality NAME. Or write your own in {short(file())}. It counts from the front desk's next start.")
    return "\n".join(out)


def keep(data):
    """Put these words beside the file, under a name that isn't taken."""
    stem, n = f"{os.path.dirname(file())}/personality-{datetime.date.today().isoformat()}", 1
    while True:
        path = f"{stem}{'' if n == 1 else f'-{n}'}.md"
        try:
            with open(path, "xb") as f:
                f.write(data)
            return path
        except FileExistsError:
            n += 1


def pick(root, name, soul):
    """Write this one's tone to the person's file, all or nothing, keeping what is there if it is no ready one."""
    name = name.lower()
    if name not in NAMES:
        raise ValueError(f"there is no personality `{name}`. There are: {', '.join(NAMES)}")
    if soul:
        return f"Nothing changed: your own {short(soul)} counts, for as long as it is there."
    tone = ready(root, name)[0]
    try:
        with open(file(), "rb") as f:
            old = f.read()
    except FileNotFoundError:
        old = b""
    kept = None
    if old.strip() and old.strip() not in (ready(root, n)[0].encode() for n in NAMES):
        kept = keep(old)
    path = os.path.realpath(file())  # through a link to the file it leads to
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(f"{path}.new", "w", encoding="utf-8") as f:
        f.write(tone + "\n")
    os.replace(f"{path}.new", path)
    said = f"The front desk talks {name.capitalize()} from its next start."
    return f"{said} Your own text is kept in {short(kept)}." if kept else said


def first_say(told, name, owner):
    """What the desk is to say once, at its first start: where this is changed. "" once `told` is there."""
    try:
        os.makedirs(os.path.dirname(told), exist_ok=True)
        with open(told, "x", encoding="utf-8"):
            pass
    except OSError:
        return ""
    others = ", ".join(n.capitalize() for n in NAMES if n != name)
    now = f"the {name.capitalize()} personality" if name else "their own text"
    return (f"In your first reply of this session, after any bad news, tell {owner} once, in a line or two: the way you talk is {now}. To change it they can say "
            f'"talk like {"Plain" if name != "plain" else "Dry"}" ({others}), type `task-session personality`, or write their own in {short(file())}. '
            "It counts from your next start.")


def printed(root, told, owner):
    """What a front desk's program adds to its system prompt."""
    name, text = on(root)
    return "\n\n".join(p for p in (text, first_say(told, name, owner), shared(root, "always").strip()) if p)
