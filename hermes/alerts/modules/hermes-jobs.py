# alert-name: Hermes job failures
# every: 15m
# tier: log
# cooldown: 6h
# closes: yes
# description: A scheduled Hermes job errors, fails to deliver, falls behind schedule, or would send to a model that isn't Anthropic's.
import json, sys
from datetime import datetime
from pathlib import Path
sys.path.append(str(Path.home() / ".hermes/scripts"))
import jobslist  # what counts as failed or behind, the same for the list of jobs
jobs = json.load(open("/home/hermes/.hermes/cron/jobs.json"))["jobs"]
now = datetime.now().astimezone()
config = open("/home/hermes/.hermes/config.yaml").read()
NUDGE = {"capture-fast", "capture-drain", "alert-runner", "gmail-triage", "now-push"}  # others are logged only
for j in jobs:
    if not j.get("enabled", True):
        for kind in ("err", "deliv", "behind", "maker"):  # switched off isn't fixed
            print(f"#unsure {kind}-{j['id']}")
        continue
    cls = "\tnudge" if j["name"] in NUDGE else ""
    if other := jobslist.other_maker(j, config):
        print(f"maker-{j['id']}\t{j['name']} would send to {other}, which isn't Anthropic's\tnudge")
    for kind, mark, said in jobslist.trouble(j, now):
        words = {"err": f"failed: {said[:200]}", "deliv": f"ran but couldn't deliver: {said[:200]}",
                 "behind": f"is behind schedule (was due {str(mark)[11:16]}). The scheduler may be stuck."}[kind]
        print(f"{kind}-{j['id']}-{mark}\t{j['name']} {words}{cls}")
