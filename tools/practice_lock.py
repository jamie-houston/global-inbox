"""The practice lock: macOS `sandbox-exec`, so nothing run in practice or in a test can
write outside its own folder or leave this Mac. Test files call `require()`."""
import json
import os
import pwd
import sys

MARK = "GLOBAL_INBOX_LOCKED"
SANDBOX = "/usr/bin/sandbox-exec"


def profile(writable):
    """Sandbox rules: write only under `writable`, talk only to this Mac, ask macOS's services for nothing."""
    inside = " ".join(f"(subpath {json.dumps(os.path.realpath(p))})" for p in writable)
    return "\n".join((
        "(version 1)",
        "(allow default)",
        "(deny file-write*)",
        f'(allow file-write* {inside} (literal "/dev/null") (literal "/dev/ptmx") (literal "/dev/tty")'
        ' (regex #"^/dev/ttys[0-9]+$"))',  # terminals in the practice `hc`
        "(deny network*)",
        '(allow network-bind network-inbound (local ip "localhost:*"))',
        '(allow network-outbound (remote ip "localhost:*"))',
        f"(allow network* (local unix-socket {inside}) (remote unix-socket {inside}))",
        # services that would act for a locked program: keychain, preferences, launchd, other apps
        "(deny user-preference-write)",
        '(deny mach-lookup (global-name "com.apple.SecurityServer") (global-name "com.apple.securityd")'
        ' (global-name "com.apple.secd") (global-name "com.apple.security.agentkeychain")'
        ' (global-name-prefix "com.apple.cfprefsd")'
        ' (global-name-prefix "com.apple.pasteboard") (global-name "com.apple.lsd.mapdb")'
        ' (global-name-prefix "com.apple.windowserver") (global-name "com.apple.dock.server"))',
        "(deny lsopen)",
        "(deny appleevent-send)",
        "(deny job-creation)",
        "(deny signal)",
        "(allow signal (target same-sandbox))",
        "(allow signal (signal-number 0))"))  # "is it alive?" only; no signal that stops or kills


def command(argv, writable):
    """`argv`, locked. The environment the caller passes must hold MARK=1."""
    return [SANDBOX, "-p", profile(writable), *argv]


def locked():
    """True only if marked and a write to the real home folder is really refused."""
    if os.environ.get(MARK) != "1":
        return False
    probe = f"{pwd.getpwuid(os.getuid()).pw_dir}/.global-inbox-lock-probe-{os.getpid()}"
    try:
        os.mkdir(probe)
    except PermissionError:
        return True
    os.rmdir(probe)
    return False


def require():
    if not locked():
        sys.exit("This test only runs locked. From the repo: global-inbox practice run python3 "
                 f"tests/{os.path.basename(sys.argv[0])}   (node: global-inbox practice run node --test tests/FILE)")
