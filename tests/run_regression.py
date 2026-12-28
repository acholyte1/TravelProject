"""Windows regression runner with a disposable MySQL server and actual Edge."""
import argparse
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
LEGACY = {
    "test_countries", "test_dashboard", "test_dashboard_browser", "test_locations",
    "test_region_validation", "test_trip_countries", "test_travel", "test_trips",
    "test_visit_mysql", "test_visit_delete", "test_rating_browser",
}


class SplitResult(unittest.TextTestResult):
    """Match the app mode to each fixture. Individual test overrides still apply."""

    def startTest(self, test):
        from app import app
        module = type(test).__module__
        if module in LEGACY and test.id() != "test_rating_browser.RatingBrowserTest.test_trip_urls_in_edge":
            test.enterContext(patch.dict(app.config, TRAVEL_018_ENABLED=False))
        super().startTest(test)


@contextmanager
def private_mysql(directory, mysql_bin):
    data = directory / "data"
    init = directory / "init.sql"
    password = secrets.token_hex(24)
    os.environ.update(DB_HOST="127.0.0.1", DB_USER="root", DB_PASSWORD=password,
                      DB_NAME="travel_suite_placeholder", PYTHON_DOTENV_DISABLED="1")
    init.write_text(f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{password}';\n", encoding="ascii")
    base = [str(mysql_bin / "mysqld.exe"), "--no-defaults", f"--datadir={data}", "--console"]
    subprocess.run(base + ["--initialize-insecure"], check=True, timeout=90,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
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
    process = subprocess.Popen(
        base + ["--no-monitor", f"--port={port}", "--bind-address=127.0.0.1", "--mysqlx=OFF",
                f"--init-file={init}", "--local-infile=0"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    verified = False
    try:
        for _ in range(120):
            if process.poll() is not None:
                raise RuntimeError("Private MySQL exited during startup")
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
            raise RuntimeError("Private MySQL did not become ready")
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("default", "018-split"), required=True)
    parser.add_argument("--mysql-bin", type=Path, default=Path("C:/Program Files/MySQL/MySQL Server 9.7/bin"))
    args = parser.parse_args()
    split = args.mode == "018-split"
    sys.path.insert(0, str(ROOT))
    os.environ.update(TRAVEL_TEST_MYSQL="1", TRAVEL_TEST_EDGE="1", TRAVEL_TEST_DASHBOARD_BROWSER="1",
                      TRAVEL_TEST_MYSQL_BIN=str(args.mysql_bin.resolve()),
                      TRAVEL_018_ENABLED="1" if split else "0", TRAVEL_018_REVIEW_ONLY="0")
    with tempfile.TemporaryDirectory(prefix="travel-regression-") as tmp:
        with private_mysql(Path(tmp), args.mysql_bin.resolve()):
            suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
            count = suite.countTestCases()
            print(f"{args.mode}: discovered {count} tests", flush=True)
            if count < 260:
                raise RuntimeError("Incomplete discovery: expected at least 260 tests")
            result = unittest.TextTestRunner(
                verbosity=2, resultclass=SplitResult if split else unittest.TextTestResult
            ).run(suite)
            return result.testsRun == count and result.wasSuccessful() and not result.skipped


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
