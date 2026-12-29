"""Waits for what a test started, instead of a time in which it is usually there."""
import socket
import time


def answers(port, server, seconds=60):
    """Until `server` (a Popen) takes calls on `port`. One that ended, or never does, fails the test and says so."""
    end = time.monotonic() + seconds
    while True:
        try:
            return socket.create_connection(("127.0.0.1", port), timeout=1).close()
        except OSError as e:
            if server.poll() is not None or time.monotonic() > end:
                raise AssertionError(f"nothing answers on port {port} ({e}); the server " + (
                    "still runs" if server.poll() is None else f"ended with {server.returncode}"))
        time.sleep(0.05)
