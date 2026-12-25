"""A command on another machine, over ssh, that answers in JSON. At the address that worked last, then at the next one only if ssh surely
never got in. NotSent: it never ran. Unsure: it may have."""
import json
import re
import subprocess

from core.store import NotSent, Unsure

# ssh's own words when it never got as far as running anything
NOT_RUN = re.compile(r"^(ssh: (connect to host|Could not resolve hostname)|Connection timed out during banner exchange|"
                     r"kex_exchange_identification:|Host key verification failed|\S+: Permission denied \()", re.M)


class Ssh:
    def __init__(self, hosts, last):
        """`last`: the file that remembers which address worked."""
        self.hosts, self.last = hosts, last

    def call(self, command, data=None, seconds=45, plain=False):
        """`plain`: it answers in words, not JSON."""
        try:
            with open(self.last, encoding="utf-8") as f:
                last = f.read().strip()
        except OSError:
            last = None
        why, given = [], {"stdin": subprocess.DEVNULL} if data is None else {"input": data}
        for host in sorted(self.hosts, key=lambda h: h != last):
            argv = ["ssh", "-o", "ConnectTimeout=2", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3",
                    "-o", f"HostKeyAlias={self.hosts[0].split('@')[-1]}", host, command]
            try:  # a session of its own: Ctrl-C in the terminal doesn't cut a write in half
                r = subprocess.run(argv, capture_output=True, text=True, timeout=seconds, start_new_session=True, **given)
            except subprocess.TimeoutExpired:
                raise Unsure(f"no answer in {seconds} seconds")
            except OSError as e:
                raise NotSent(str(e))
            if r.returncode == 255 and NOT_RUN.search(r.stderr):
                why.append(r.stderr.strip().splitlines()[-1][:150])
                continue
            if host != last:
                with open(self.last, "w", encoding="utf-8") as f:
                    f.write(host)
            if r.returncode:
                raise Unsure((r.stdout.strip() or r.stderr.strip() or f"exit code {r.returncode}")[-300:])
            if plain:
                return r.stdout
            try:
                return json.loads(r.stdout)
            except ValueError:
                raise Unsure("its answer doesn't read")
        raise NotSent("; ".join(why) or "no address in the settings")
