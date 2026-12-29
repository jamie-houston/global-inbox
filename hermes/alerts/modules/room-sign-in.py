# alert-name: Claude sign-in on the server ends
# every: 1d@09:20
# tier: nudge
# cooldown: 6d
# closes: yes
# area: home
# description: The Claude in the room on the NUC (global-inbox) is signed in for a year. From 14 days before that ends: once a week, until there is a newer sign-in. It knows only the day of the sign-in, which the room tells Hermes when it takes the notes. Off as long as there is no room.
import json
from datetime import date, timedelta
from pathlib import Path

import alertlib

YEAR, BEFORE = timedelta(days=365), 14
file = Path.home() / ".hermes/state/room.json"
signed = json.loads(file.read_text()).get("signed_in") if file.exists() else ""
if not signed:
    print("#status no room, or not signed in yet")
else:
    ends = date.fromisoformat(signed) + YEAR
    left = (ends - alertlib.now().date()).days
    day = f"{ends:%B} {ends.day}"
    print(f"#status good until {day}, {ends.year}")
    if left <= BEFORE:
        when = f"ends on {day}, in {left} day{'' if left == 1 else 's'}" if left > 0 else f"ended on {day}" if left < 0 else "ends today"
        print(f"ends\tThe server's Claude sign-in {when}. Then nothing answers while the Mac is shut. About 5 minutes on the Mac: runbook, \"The room\", \"A new sign-in\".")
