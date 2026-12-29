# alert-name: Bank fraud & security emails
# every: 30m
# tier: alarm
# area: financial
# cooldown: 30d
# description: A recent email that looks like a fraud, unusual-activity, declined-card or account-security alert.
import json, sys
import alertlib
from alertlib import FRAUD_WORDS, quiet_copy
Q = "newer_than:1d -category:promotions -category:social subject:(%s)" % " OR ".join(f'"{w}"' for w in FRAUD_WORDS)
sys.path.append(alertlib.SCRIPTS)
import source_gmail

for m in source_gmail.search(Q, 10, 90):
    subject, snippet = m.get("subject", ""), m.get("snippet", "")
    try:
        secret = bool(alertlib.SECRET.search(f"{subject} {snippet}"))
        first = alertlib.lead(snippet, secret)
        what = first if first and alertlib.GENERIC.fullmatch(subject.strip()) else subject
        alert = alertlib.news(m, what, alertlib.ask(f"{subject} {first}"), secret)
    except Exception:  # an odd email still alerts: sender and subject, everything that could be a code masked
        alert = alertlib.news(m, subject, "Open the email and check.", True)
    if quiet_copy(f"{subject} {snippet}"):
        alert["class"] = "log"
    print(json.dumps({"key": m["id"], **alert}))
