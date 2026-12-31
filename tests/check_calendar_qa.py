"""Standalone Windows probes using the regression runner's disposable MySQL."""
from contextlib import closing
from http.client import HTTPConnection
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from threading import Event
from unittest.mock import patch
from urllib.parse import urlsplit

from werkzeug import serving
import edge_suite
import run_regression as runner


def idle_probe(control):
    accepted = Event()
    original = serving.make_server

    def observed(*args, **kwargs):
        if control:
            kwargs["threaded"] = False
        server = original(*args, **kwargs)
        accept = server.get_request

        def notify():
            result = accept()
            accepted.set()
            return result

        server.get_request = notify
        return server

    with patch.object(serving, "make_server", observed), edge_suite.server_url("/calendar") as url:
        address = ("127.0.0.1", urlsplit(url).port)
        with socket.create_connection(address, timeout=5) as idle, closing(
                HTTPConnection(*address, timeout=5)) as active:
            if not accepted.wait(5):
                raise TimeoutError("Idle connection not accepted")
            active.request("GET", "/calendar?month=5")
            if control:
                # Peek without consuming the response. Releasing the idle socket
                # must unblock the exact same pending request.
                active.sock.settimeout(1)
                try:
                    active.sock.recv(1, socket.MSG_PEEK)
                except socket.timeout:
                    idle.close()
                else:
                    raise AssertionError("Single-thread control did not block")
                active.sock.settimeout(5)
            response = active.getresponse()
            if response.status != 200 or b"calendar-results" not in response.read():
                raise AssertionError("Unexpected calendar response")
            print("IDLE", "control blocked then released" if control else "threaded idle still open",
                  response.status, flush=True)


def fault_probes(tmp):
    source = (runner.ROOT / "tests/calendar-filters-edge.cjs").read_text(encoding="utf8")
    nav = "page.goto(url.href),"
    close = "await browser.close();"
    if source.count(nav) != 1 or source.count(close) != 1:
        raise AssertionError("Unexpected calendar script")
    with edge_suite.server_url("/calendar") as url:
        for label, trigger, expected in (
            ("navigation", "Promise.reject(new Error('QA_NAV')),", "QA_NAV"),
            ("both", "Promise.reject(new Error('QA_NAV')),", "QA_NAV"),
            ("response", nav, "page.waitForResponse: Timeout"),
        ):
            code = source.replace(nav, trigger)
            if label == "both":
                code = code.replace(close, close + " throw new Error('QA_CLOSE');")
            if label == "response":
                code = code.replace("scope=calendar'))", "scope=never'), {timeout: 1500})")
            script = tmp / "calendar-filters-edge.cjs"
            script.write_text(code, encoding="utf8")
            result = subprocess.run(["node", "--unhandled-rejections=strict", str(script), url],
                                    capture_output=True, text=True, encoding="utf8", timeout=45)
            err = result.stderr
            if (result.returncode != 1 or expected not in err or "EDGE_OK" in result.stdout
                    or "triggerUncaughtException" in err or "Target page, context or browser has been closed" in err
                    or (label == "both" and "Secondary browser cleanup error: QA_CLOSE" not in err)):
                raise AssertionError((label, result.returncode, err[-800:]))
            try:
                edge_suite.check_output("calendar-filters", result.returncode, result.stdout)
            except RuntimeError:
                print("DETECTED", label, "exit=1", err[:250], flush=True)
            else:
                raise AssertionError("Unexpected success")


def main():
    print(sys.version, flush=True)
    sys.path.insert(1, str(runner.ROOT))
    os.environ.update(TRAVEL_TEST_MYSQL="1", TRAVEL_TEST_EDGE="1",
                      TRAVEL_018_REVIEW_ONLY="0", PYTHON_DOTENV_DISABLED="1")
    with tempfile.TemporaryDirectory() as tmp, runner.private_mysql(
            Path(tmp), Path("C:/Program Files/MySQL/MySQL Server 9.7/bin")):
        idle_probe(True)
        idle_probe(False)
        fault_probes(Path(tmp))
        for attempt in range(1, 6):
            edge_suite.run_case("calendar-filters")
            print("CALENDAR PASS", attempt, flush=True)


if __name__ == "__main__":
    main()
