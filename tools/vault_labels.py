"""The look at the vault's project notes, in one file so it can run on either copy of the vault: `global-inbox check` imports it on
the Mac, and sends it to Hermes (`python3 - vault`) when macOS keeps the Mac's copy from it (a launchd job can't read the Documents folder).
Read-only, and only `areas/`. Prints the findings as JSON."""
import json, os, re, sys


def project_notes(vault):
    """{note path: {key: value}} for each `type: project` note under the vault's areas/ (frontmatter only; a quoted value loses its quotes)."""
    found = {}
    for folder, dirs, files in os.walk(f"{vault}/areas"):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in files:
            if not name.endswith(".md"):
                continue
            try:
                with open(f"{folder}/{name}", encoding="utf-8") as f:
                    text = f.read(4000)
            except (OSError, UnicodeDecodeError):
                continue
            if not text.startswith("---\n") or "\n---" not in text[4:]:
                continue
            fm = dict(m.groups() for m in re.finditer(r"^([\w-]+):[ \t]*(.*?)[ \t]*$", text[4:text.index("\n---", 4)], re.M))
            if fm.get("type") == "project":
                found[f"{folder}/{name}"] = {k: v.strip("\"'") for k, v in fm.items()}
    return found


def look(vault):
    """Every `type: project` note has a label (`todoist-label`) that is a slug, unique, and not an area's name; every
    folder with `stories/README.md` has a project note. A line each. Raises if the folder can't be listed (os.walk alone would find nothing and say so to no one)."""
    top = os.listdir(f"{vault}/areas")
    notes, bad, seen = project_notes(vault), [], {}
    areas = {fm.get("area") for fm in notes.values()} | set(top)
    for path in sorted(notes):
        label, rel = notes[path].get("todoist-label", ""), os.path.relpath(path, vault)
        if not re.fullmatch(r"[a-z0-9-]+", label):
            bad.append(f"project note {rel} has label {label!r}, which is not a slug (a-z, 0-9, -)")
        elif label in areas:
            bad.append(f"project note {rel} has label {label!r}, which is an area's name")
        elif label in seen:
            bad.append(f"project notes {seen[label]} and {rel} both have label {label!r}")
        else:
            seen[label] = rel
    have = {os.path.dirname(p) for p in notes}
    for folder, dirs, files in os.walk(f"{vault}/areas"):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        if os.path.isfile(f"{folder}/stories/README.md") and folder not in have:
            bad.append(f"{os.path.relpath(folder, vault)} has stories/ but no project note (type: project) beside it")
    return bad


if __name__ == "__main__":
    print(json.dumps(look(sys.argv[1])))
