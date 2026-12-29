# alert-name: Hermes files differ from the installed number
# every: 1d@09:30
# tier: log
# cooldown: 3d
# description: A script, alert module or alertlib on the container no longer matches the manifest of the live numbered install (edited on Hermes, or copied there some other way), or a job's text is not the same as its file in ~/.hermes/prompts. A stale alert-runner was once caught only after a week.
import hashlib, json
from pathlib import Path
HOME = Path.home()
RELEASES = HOME / ".hermes/releases"
if not (RELEASES / "current").is_file():
    print("no-install\tNo numbered install is recorded on Hermes, so edits there can't be seen.")
    raise SystemExit
n = (RELEASES / "current").read_text().strip()
for line in (RELEASES / n / "manifest").read_text().splitlines():
    if not line or line.startswith("#"):
        continue
    digest, _, path = line.split(" ", 2)
    live = HOME / path
    if not live.exists():
        print(f"missing-{live.name}\t{live} is in install {n} but gone from Hermes.")
        continue
    now = hashlib.sha256(live.read_bytes()).hexdigest()
    if now != digest:
        print(f"drift-{live.name}-{now[:8]}\t{path} on Hermes differs from install {n} (edited on the container, or copied there outside the install).")

# A job's text lives in Hermes's job list. The install only puts its source in ~/.hermes/prompts/<job's name>.prompt.
def plain(text):  # a space or a line end more or less, at the end of a line or of the text, is no difference
    return [line.rstrip() for line in text.strip().splitlines()]

files = sorted((HOME / ".hermes/prompts").glob("*.prompt"))
jobs = json.loads((HOME / ".hermes/cron/jobs.json").read_text())["jobs"] if files else []
for file in files:
    same_name = [j for j in jobs if j["name"] == file.stem]
    if not same_name:
        print(f"job-text-{file.stem}-gone\tNo job on Hermes is called {file.stem}, but its text is in {file}.")
    for job in same_name:
        text = job.get("prompt") or ""
        if plain(text) != plain(file.read_text()):
            now = hashlib.sha256(text.encode()).hexdigest()[:8]
            print(f"job-text-{file.stem}-{now}\tThe text of the job {file.stem} differs from its file. If the file is right, on Hermes: "
                  f"~/.local/bin/hermes cron edit {job['id']} --prompt \"$(cat ~/.hermes/prompts/{file.name})\"  If the job is right, bring its text into the vault's file.")
