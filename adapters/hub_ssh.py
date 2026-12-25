"""The hub over ssh: `gi take` there reads a batch and prints its reply. It may be sent again after
any failure, as `core/hub.py` numbers every line."""
import base64
import json
import shlex

from adapters.ssh import Ssh

GI = "exec ~/.local/bin/gi"  # in the home of whoever the address signs in as


class Hub:
    def __init__(self, settings, folder):
        self.name, self.ssh = settings["name"], Ssh(settings["hosts"], f"{folder}/hub-host")

    def swap(self, batch):
        return self.ssh.call(f"{GI} take", json.dumps(batch, ensure_ascii=False), 20)

    def lines(self, machine):
        return self.ssh.call(f"{GI} lines {machine}", None, 30)

    def view(self, args):
        """`gi view` for the phone's own list, as typed there: its words, or with no arguments the list."""
        return self.ssh.call(f"{GI} view --on=phone {shlex.join(args or ['--json'])}", None, 30, plain=bool(args))

    def picture(self, name):
        """One that came with an answer from outside (`core/guest.py`): its bytes, none if it isn't there any more."""
        return base64.b64decode(self.ssh.call(f"{GI} picture {name}", None, 60)["jpeg"] or "")
