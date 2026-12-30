"""Areas: what a project belongs to, never finished. A note of `type: area` gives one a name and, with `repo:`, the folder where the
sessions of its projects start. An area without a note still works, and without any area note everything is as it was."""
import glob
import os
import re

FIVE = ("work", "home", "personal", "family", "financial")  # the words there always were; the server's task app has a place for each


def read(vault, tops):
    """(the area notes, the `area:` words of the project notes) under these folders of the vault. A note is {label, name, repo, path}: the
    label is the file's name, the name its first heading."""
    out, used = {}, []
    for path in (p for top in tops for p in sorted(glob.glob(f"{vault}/{glob.escape(top)}/**/*.md", recursive=True))):
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except (OSError, UnicodeDecodeError):
            continue
        front = re.match(r"---\n(.*?)\n---", text, re.S)
        kind = front and re.search(r"(?m)^type:[ \t]*(area|project)[ \t]*$", front[1])
        if not kind:
            continue
        if kind[1] == "project":
            said = re.search(r"(?m)^area:[ \t]*(.*)$", front[1])
            used.append(said[1].strip().strip("\"'") if said else "")
            continue
        repo = re.search(r"(?m)^repo:[ \t]*(.*)$", front[1])
        heading = re.search(r"(?m)^#[ \t]+(.+?)[ \t]*$", text[front.end():])
        label = os.path.basename(path).removesuffix(".md")
        out.setdefault(label, {"label": label, "name": heading[1] if heading else label,
                               "repo": repo[1].strip().strip("\"'") if repo else "", "path": path})
    return out, used


def notes(vault, tops):
    """{label: note} of the areas that have one."""
    return read(vault, tops)[0]


def known(noted, used=()):
    """{label: name} of the areas, by name: those with a note, and other words that a project or task uses. None without any area note:
    then each place keeps the list it had."""
    if not noted:
        return None
    names = {**{a: a.capitalize() for a in used if a and a != "inbox"}, **{k: n["name"] for k, n in noted.items()}}
    return dict(sorted(names.items(), key=lambda x: (x[1].lower(), x[0])))
