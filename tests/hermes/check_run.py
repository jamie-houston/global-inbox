"""One check of the alerts, run here on made-up answers and at a made-up time: what it prints and how it ends. For the
tests that hold a moved check to what it said before (test_alert_moves*.py)."""
import contextlib, datetime, io, json, os, runpy, socket, subprocess, urllib.request
from pathlib import Path
from unittest import mock

from test_reaching import HERE, alertlib

MODULES = HERE / "alerts/modules"
ENV = "HA_TOKEN=made-up-token\nPVE_MON_TOKEN=made-up-pve\n"


def clock(at):
    class Then(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            t = datetime.datetime.fromisoformat(at)
            return t.astimezone(tz) if tz else t
    return Then


def web(table, asked):
    """`urlopen` over {end of an address: answer}; an answer that is an exception is raised, an unlisted address is down."""
    def urlopen(req, *a, **k):
        url = getattr(req, "full_url", req)
        asked.append(url)
        answer = next((v for end, v in table.items() if url.endswith(end)), OSError("made-up: no answer"))
        if isinstance(answer, BaseException):
            raise answer
        return io.BytesIO(json.dumps(answer).encode())
    return urlopen


def run(name, state, table=None, settings=None, at="2026-03-04T12:30:00", env=ENV, command=None, folder=MODULES,
        closed_ports=(), asked=None):
    """(printed lines, 0 or 1, why it ended). `command` stands in for subprocess.run."""
    read = Path.read_text
    out = io.StringIO()
    files = {"/home/hermes/.hermes/.env": env}

    def connect(address, *a, **k):
        if address[0] in closed_ports:
            raise OSError("made-up: closed")
        return mock.MagicMock()

    extra = {} if settings is None else {"ALERT_SETTINGS": json.dumps(settings)}
    with mock.patch.object(Path, "read_text", lambda p, *a, **k: files[str(p)] if str(p) in files else read(p, *a, **k)), \
            mock.patch.object(urllib.request, "urlopen", web(table or {}, [] if asked is None else asked)), \
            mock.patch.object(subprocess, "run", command or mock.Mock(side_effect=AssertionError("ran a command"))), \
            mock.patch.object(socket, "create_connection", connect), \
            mock.patch.object(datetime, "datetime", clock(at)), \
            mock.patch.dict("os.environ", {"ALERT_STATE": str(state), **extra}), contextlib.redirect_stdout(out):
        if settings is None:
            os.environ.pop("ALERT_SETTINGS", None)
        code, why = 0, ""
        try:
            runpy.run_path(str(Path(folder) / f"{name}.py"), run_name="__main__")
        except SystemExit as e:
            code, why = (1, str(e.code)) if e.code else (0, "")
        except Exception as e:
            code, why = 1, f"{type(e).__name__}: {e}"
    return out.getvalue().splitlines(), code, why


def header(name, folder=MODULES, entry=None):
    """What the runner and the Alerts page read of a check: its header, with its entry over it."""
    m = alertlib.read_header(Path(folder) / f"{name}.py")
    if entry is not None:
        m = alertlib._from_settings(name, m, entry)
    return {k: m[k] for k in alertlib.HEADERS}
