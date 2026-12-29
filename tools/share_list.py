"""`share/list.txt`: which files go into the copy others get."""
import fnmatch


def pick(names, text):
    """(the names the list takes, the patterns that took nothing: a file that was renamed or removed)."""
    patterns = [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]
    wanted = [p for p in patterns if not p.startswith("!")]
    left_out = [p[1:] for p in patterns if p.startswith("!")]
    found = {p: [n for n in names if fnmatch.fnmatchcase(n, p)] for p in wanted}
    taken = {n for hits in found.values() for n in hits if not any(fnmatch.fnmatchcase(n, p) for p in left_out)}
    return sorted(taken), [p for p in wanted if not found[p]]
