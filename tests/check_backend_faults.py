"""Negative probes for the backend binding and connection contract."""
import ast
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
ID = "test_dashboard_018_http.Dashboard018HTTP.test_ac04_typed_dashboard_recovery"


def target_probe():
    tree = ast.parse((ROOT / "tests/run_regression.py").read_text(encoding="utf8"))
    fn, = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "isolated_connect"]
    fake = Mock()
    scope = dict(port=54321, connect=fake)
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "run_regression.py", "exec"), scope)
    scope["isolated_connect"](host="127.0.0.1", port=54321)
    fake.assert_called_once()
    fake.reset_mock()
    try:
        scope["isolated_connect"](host="127.0.0.1", port=3306)
    finally:
        fake.assert_not_called()
        print("wrong target driver calls=0")


def request_probe():
    import unittest
    sys.path[:0] = [str(Path.cwd()), str(ROOT / "tests"), str(ROOT)]
    import app
    app.app.testing = True
    import services.stats
    import backend_connections
    for module in (services.stats, backend_connections):
        assert Path(module.__file__).resolve().is_relative_to(Path.cwd())
    suite = unittest.defaultTestLoader.loadTestsFromName(ID)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)


def main():
    stats = "services/stats.py"
    call = "conn = db.get_connection()"
    cases = [
        ("control", None, "", "", ""),
        ("old-only", "backend_connections.py", '"db.get_connection"', '"app.get_connection", create=True',
         "Unexpected connection outside service mock"),
        ("captured", stats, "import db\n", "import db\nfrom db import get_connection as captured\n",
         "Unexpected connection outside service mock"),
        ("extra", stats, call, call + "\n        db.get_connection()", "Called 2 times"),
        ("missing", stats, "data = queries.load_dashboard(cursor)", "pass", "Called 0 times"),
        ("target", None, "", "", "RuntimeError: Connection outside the disposable MySQL instance"),
    ]
    for label, path, before, after, marker in cases:
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            shutil.copytree(ROOT / "services", work / "services", ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copy(ROOT / "tests/backend_connections.py", work)
            if path:
                source = (work / path).read_text(encoding="utf8")
                assert source.count(before) == 1
                source = source.replace(before, after)
                if label == "captured":
                    assert source.count(call) == 1
                    source = source.replace(call, "conn = captured()")
                (work / path).write_text(source, encoding="utf8")
            env = dict(os.environ, PYTHON_DOTENV_DISABLED="1", DB_NAME="travel_018_test_fake",
                       DB_HOST="127.0.0.1", DB_USER="dummy", DB_PASSWORD="fixture", TRAVEL_018_REVIEW_ONLY="0")
            result = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), label],
                                    cwd=work, env=env, capture_output=True, encoding="utf8", timeout=30)
            output = result.stdout + result.stderr
            expected = "driver calls=0" if label == "target" else "Ran 1 test"
            if result.returncode != int(bool(marker)) or marker not in output or expected not in output:
                raise AssertionError(output)
            print(label, "exit", result.returncode, expected, marker or "OK", flush=True)


def deny_socket(event, args):
    if event == "socket.connect":
        raise AssertionError("Network access prohibited in mock probe")


if __name__ == "__main__":
    sys.addaudithook(deny_socket)
    if len(sys.argv) == 1:
        main()
    elif sys.argv[1] == "target":
        target_probe()
    else:
        request_probe()
