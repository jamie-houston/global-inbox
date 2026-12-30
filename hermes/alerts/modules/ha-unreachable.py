# alert-name: Home Assistant unreachable
# every: 5m
# tier: alarm
# area: home
# cooldown: 4h
# closes: yes
# description: HA stops answering on two checks in a row (~5-10 min). Phone pushes route through HA, so this arrives via Discord (phone push fails, noted in the message).
import os
from pathlib import Path
from alertlib import home_assistant
ha = home_assistant()
f = Path(os.environ["ALERT_STATE"]) / "fails"
try:
    ha(timeout=15)
    f.write_text("0")
    print("#status Home Assistant answering")
except Exception as e:
    n = int(f.read_text() or 0) + 1 if f.exists() else 1
    f.write_text(str(n))
    print(f"#status HA failed {n} check(s) in a row: {e}")
    if n >= 2:
        print(f"down\tHome Assistant isn't answering ({e}). Phone pushes and the heartbeat watchdog depend on it — check the HA host.")
    else:
        print("#unsure")  # failed once: neither down nor answering
