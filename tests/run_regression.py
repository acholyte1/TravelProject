"""Windows regression runner with a disposable MySQL server and actual Edge."""
import argparse
from collections import Counter, defaultdict
import contextlib
import hashlib
import io
import json
import traceback
import threading
import zipfile
from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import pymysql

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def private_mysql(directory, mysql_bin):
    data = directory / "data"
    init = directory / "init.sql"
    password = secrets.token_hex(24)
    os.environ.update(DB_HOST="127.0.0.1", DB_USER="root", DB_PASSWORD=password,
                      DB_NAME="travel_suite_placeholder", PYTHON_DOTENV_DISABLED="1")
    init.write_text(f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{password}';\n", encoding="ascii")
    base = [str(mysql_bin / "mysqld.exe"), "--no-defaults", f"--datadir={data}", "--console"]
    log = directory / "mysql-startup.log"

    def startup_error(reason):
        tail = log.read_text(encoding="utf8", errors="replace").replace(password, "[redacted]")
        return RuntimeError(f"{reason} (MySQL console tail)\n{tail[-4000:]}")

    with log.open("wb") as output:
        try:
            subprocess.run(base + ["--initialize-insecure"], check=True, timeout=90,
                           stdout=output, stderr=subprocess.STDOUT)
        except (OSError, subprocess.SubprocessError) as exc:
            raise startup_error("MySQL initialization failed") from exc
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    if port == 3306:
        raise RuntimeError("Refusing the standard MySQL port")
    connect = pymysql.connect

    def isolated_connect(**kwargs):
        if (kwargs.get("host") != "127.0.0.1" or kwargs.get("port", port) != port
                or kwargs.get("unix_socket") or kwargs.get("read_default_file")):
            raise RuntimeError("Connection outside the disposable MySQL instance")
        return connect(**{**kwargs, "port": port})

    admin = dict(host="127.0.0.1", user="root", password=password, connect_timeout=2, autocommit=True)
    with log.open("ab") as output:
        process = subprocess.Popen(
            base + ["--no-monitor", f"--port={port}", "--bind-address=127.0.0.1", "--mysqlx=OFF",
                    f"--init-file={init}", "--local-infile=0"],
            stdout=output, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    verified = False
    try:
        for _ in range(120):
            if process.poll() is not None:
                raise startup_error(f"Private MySQL exited during startup: {process.returncode}")
            try:
                with isolated_connect(**admin) as db, db.cursor() as cur:
                    cur.execute("SELECT VERSION(), @@datadir, @@port, @@transaction_isolation")
                    version, server_dir, server_port, isolation = cur.fetchone()
                if Path(server_dir).resolve() != data.resolve() or server_port != port:
                    raise RuntimeError("MySQL data directory or port mismatch")
                verified = True
                init.unlink()
                print(f"Verified private MySQL {version}, {isolation}, loopback:{port}", flush=True)
                if isolation != "REPEATABLE-READ":
                    raise RuntimeError("Expected REPEATABLE-READ")
                break
            except pymysql.OperationalError:
                time.sleep(0.25)
        else:
            raise startup_error("Private MySQL did not become ready")
        with patch.object(pymysql, "connect", isolated_connect):
            yield
    finally:
        if process.poll() is None:
            try:
                if verified:
                    with isolated_connect(**admin) as db, db.cursor() as cur:
                        cur.execute("SHUTDOWN")
                    process.wait(timeout=30)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()


BASE = "c41b8a09d2574fc1622bb286c2f3e5fe1cc7e499"
IDS = json.loads((ROOT / "tests/regression_ids.json").read_text(encoding="utf8"))
GROUPS = ("current", "migration", "history", "edge")
# Includes MySQL initialization and shutdown. Edge has four 180-second cases.
LIMITS = dict(current=900, migration=300, history=240, edge=900)


def exact(expected, actual):
    expected, actual = Counter(expected), Counter(actual)
    if expected != actual or any(n != 1 for n in expected.values()):
        raise RuntimeError(f"Missing={expected-actual}, unexpected={actual-expected}, "
                           f"duplicates={[k for k,v in expected.items() if v>1]}")


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


class RequiredResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.started, self.stopped, self.passed = [], [], []
        self.scenarios = defaultdict(list)

    def startTest(self, test):
        import app
        if app.typed_018() != (os.environ["TRAVEL_018_ENABLED"] == "1") or app.app.config["TRAVEL_018_REVIEW_ONLY"]:
            raise RuntimeError(f"Unexpected mode at {test.id()}")
        self.started.append(test.id())
        super().startTest(test)

    def stopTest(self, test):
        self.stopped.append(test.id())
        super().stopTest(test)

    def addSuccess(self, test):
        self.passed.append(test.id())
        super().addSuccess(test)

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is None:
            params = subtest.params
            if "scenario" in params:
                self.scenarios[test.id()].append(params["scenario"])
            if "flag" in params and test.id().endswith("_edit_preserves_unlimited"):
                self.scenarios[test.id()].append(params["flag"])
            if "view" in params and "purpose" in params:
                self.scenarios[test.id()].append(params["view"] + "/" + params["purpose"])

    def verify(self, expected, history=False):
        if not self.wasSuccessful() or self.skipped or self.expectedFailures or self.testsRun != len(expected):
            raise RuntimeError(f"Regression failed: skip={len(self.skipped)}, expected failures={len(self.expectedFailures)}")
        for actual in (self.started, self.stopped, self.passed):
            exact(expected, actual)
        if not history:
            for name in expected:
                wanted = IDS["scenarios"].get(name, [])
                if name.endswith((".test_all_types_and_review_mode", ".test_review_only_links")):
                    wanted = [f"trip_{kind}_purpose_view/{purpose}" for kind in ("country", "location")
                              for purpose in ("LIFE", "WORK", "TRIP", "PICK")]
                if wanted:
                    exact(wanted, self.scenarios[name])
                    print("SCENARIOS", name, *wanted)


def run_methods(group, root):
    history = group == "history"
    tests = root / "tests"
    sys.path[:2] = [str(tests), str(root)]
    loader = unittest.TestLoader()
    discovered = list(flatten(loader.discover(str(tests))))
    if loader.errors:
        raise RuntimeError(loader.errors)
    import app
    if Path(app.__file__).resolve() != root / "app.py" or app.typed_018() == history:
        raise RuntimeError("Wrong application or mode")
    for case in discovered:
        if Path(sys.modules[type(case).__module__].__file__).resolve().parent != tests:
            raise RuntimeError("Unexpected test source")
    common = IDS["current"] + IDS["migration"]
    inventory = common + (IDS["history"] if history else IDS["current_extra"] + IDS["migration_extra"])
    exact(inventory, [case.id() for case in discovered])
    expected = IDS[group] + IDS[group + "_extra"]
    selected = [case for case in discovered if case.id() in expected]
    exact(expected, [case.id() for case in selected])
    print(f"COLLECT {group} inventory={len(inventory)} selected={len(selected)} mode={app.typed_018()}", flush=True)
    result = unittest.TextTestRunner(verbosity=2, resultclass=RequiredResult).run(unittest.TestSuite(selected))
    result.verify(expected, history)
    if app.typed_018() == history:
        raise RuntimeError("Mode not restored")


def run_edge():
    import edge_suite
    exact(IDS["edge"], list(edge_suite.CASES))
    passed = []
    for case in IDS["edge"]:
        try:
            edge_suite.run_case(case)
        except Exception:
            traceback.print_exc()
        else:
            print("EDGE PASS", case, flush=True)
            passed.append(case)
    exact(IDS["edge"], passed)


def worker(group, mysql_bin):
    history = group == "history"
    os.environ.update(TRAVEL_TEST_MYSQL="1", TRAVEL_TEST_EDGE="1", TRAVEL_TEST_DASHBOARD_BROWSER="1",
                      TRAVEL_TEST_MYSQL_BIN=str(mysql_bin), TRAVEL_018_ENABLED="0" if history else "1",
                      TRAVEL_018_REVIEW_ONLY="0", PYTHON_DOTENV_DISABLED="1")
    os.environ.pop("CHROMIUM_EXECUTABLE", None)
    with tempfile.TemporaryDirectory(prefix="travel-regression-") as tmp:
        root = ROOT
        if history:
            archive = subprocess.check_output(["git", "archive", "--format=zip", BASE], cwd=ROOT)
            root = Path(tmp).resolve() / "baseline"
            with zipfile.ZipFile(io.BytesIO(archive)) as files:
                if files.comment.decode() != BASE:
                    raise RuntimeError("Archive commit mismatch")
                files.extractall(root)
            print("BASE", BASE, "archive sha256", hashlib.sha256(archive).hexdigest())
        sys.path[:0] = [str(root / "tests"), str(root)]
        with contextlib.chdir(root), private_mysql(Path(tmp), mysql_bin):
            if group == "edge":
                run_edge()
            else:
                run_methods(group, root)
    print("COMPLETE", group, flush=True)


def completed(group, code, markers):
    return code == 0 and markers == ["COMPLETE " + group]


def supervise(group, mysql_bin, *, command=None, timeout=None):
    limit = LIMITS[group] if timeout is None else timeout
    cmd = command or [sys.executable, "-B", "-u", "-X", "utf8", str(Path(__file__).resolve()),
                      "--worker", group, "--mysql-bin", str(mysql_bin)]
    # The parent owns the scratch directory even if taskkill stops Python
    # before the worker can run its own finally blocks.
    with tempfile.TemporaryDirectory(prefix="travel-supervisor-") as scratch:
        env = dict(os.environ, TEMP=scratch, TMP=scratch, TMPDIR=scratch)
        print(f"START {group} timeout={limit}s", flush=True)
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              encoding="utf8", errors="replace", env=env) as proc:
            markers = []

            def drain():
                for line in proc.stdout:
                    print(line, end="", flush=True)
                    if line.startswith("COMPLETE "):
                        markers.append(line.strip())

            reader = threading.Thread(target=drain, daemon=True)
            reader.start()
            try:
                code = proc.wait(timeout=limit)
            except subprocess.TimeoutExpired:
                print(f"TIMEOUT {group} after {limit}s pid={proc.pid}", file=sys.stderr, flush=True)
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], check=True, timeout=30)
                proc.wait(timeout=15)
                return False
            finally:
                reader.join(timeout=10)
            return not reader.is_alive() and completed(group, code, markers)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("018-full", *GROUPS), default="018-full")
    parser.add_argument("--mysql-bin", type=Path, default=Path("C:/Program Files/MySQL/MySQL Server 9.7/bin"))
    parser.add_argument("--worker", choices=GROUPS, help=argparse.SUPPRESS)
    args = parser.parse_args()
    mysql_bin = args.mysql_bin.resolve()
    if args.worker:
        worker(args.worker, mysql_bin)
        return True
    if args.mode in GROUPS:
        return supervise(args.mode, mysql_bin)
    print("Python", sys.version, flush=True)
    counts = [len(IDS[k]) for k in (*GROUPS, "history_extra", "current_extra", "migration_extra", "scenarios")]
    if counts != [234, 21, 5, 4, 7, 3, 1, 8]:
        raise RuntimeError("Unapproved inventory")
    subprocess.run(["node", "-e", "console.log(process.version,require('playwright/package.json').version)"],
                   cwd=ROOT, check=True)
    passed = []
    for group in GROUPS:
        if supervise(group, mysql_bin):
            passed.append(group)
    exact(GROUPS, passed)
    print("PASS originals=260 edge=4 skipped=0 missing=0")
    return True


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
