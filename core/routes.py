"""Who gets a message. The routes file is a table a person edits, `| kind | to | goes to |`; the first row that fits wins, `*` fits
anything. `to` is a kind of party (person, agent, job) or a name. One that doesn't read is not used: the last good copy is."""
import hashlib
import os

PLACES = {"queue": "the worker's queue", "questions": "the list of open questions", "next run": "the task's next run", "record": "kept, not shown"}
BUILT_IN = """
| kind | to | goes to |
|---|---|---|
| task | job | queue |
| question | person | questions |
| finished | person | questions |
| cant | person | questions |
| alert | person | questions |
| answer | agent | next run |
| note | * | record |
"""


def parse(text):
    rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in text.splitlines() if line.strip().startswith("|")]
    rows = rows[2:]  # the heading and the line under it
    for r in rows:
        if len(r) != 3 or r[2] not in PLACES:
            raise ValueError(f"route `{' | '.join(r)}`: needs three columns, the last one of {', '.join(PLACES)}")
    if not rows:
        raise ValueError("no table in it")
    return rows


class Routes:
    def __init__(self, path, folder):
        """`path`: the routes file, or None for the built-in table. `folder`: where the last good copy is kept."""
        good, self.problem = f"{folder}/routes.good.md", None
        text = BUILT_IN
        if path:
            try:
                with open(os.path.expanduser(path), encoding="utf-8") as f:
                    text = f.read()
                self.rows = parse(text)
                with open(f"{good}.new", "w", encoding="utf-8") as f:
                    f.write(text)
                os.replace(f"{good}.new", good)
            except (OSError, ValueError) as e:
                text = BUILT_IN
                if os.path.exists(good):
                    with open(good, encoding="utf-8") as f:
                        text = f.read()
                self.problem = f"the routes file can't be used ({e}); going by {'the last good copy' if os.path.exists(good) else 'the built-in routes'}"
        self.rows, self.text = parse(text), text
        self.version = hashlib.sha256(text.encode()).hexdigest()[:8]

    def place(self, message):
        """Where it goes, or None: no row fits."""
        for kind, to, place in self.rows:
            if kind in ("*", message["kind"]) and to in ("*", message["to"]["kind"], message["to"]["name"]):
                return place
        return None
