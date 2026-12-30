"""Offline negative checks for the regression runner. No browser or DB is opened."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import ast
import io
import re
import subprocess
import sys
import unittest
from unittest.mock import MagicMock, patch

import edge_suite
import run_regression as runner
from coverage_contract import BASELINE, GUARD
import legacy_guard
import tempfile
from pathlib import Path
import zipfile
from worker_guard import is_abort


class RunnerChecks(unittest.TestCase):
    def test_inventory(self):
        # Historical code lives only in the pinned archive. Check entry points
        # without importing the app or evaluating personal DB configuration.
        files = [*runner.ROOT.glob("*.py"), *(runner.ROOT / "templates").rglob("*.html"),
                 *(runner.ROOT / "static/js").glob("*.js")]
        forbidden = re.compile(r"TRAVEL_018_ENABLED|typed_018|parse_unlimited_visit")
        for path in files:
            source = path.read_text(encoding="utf8")
            match = forbidden.search(source)
            if match:
                self.fail(f"Legacy reference in {path.name}: {match[0]}")
        tree = ast.parse((runner.ROOT / "dashboard.py").read_text(encoding="utf8"))
        symbols = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
        self.assertFalse(symbols & {"load_dashboard", "build_dashboard", "first_visit_groups"})
        self.assertTrue({"duration", "percent", "days_in_year", "highlight", "valid_range",
                         "overlap_year", "mean", "date_years"} <= symbols)
        for ids in ([], ["a", "a"], ["b"], ["a", "b"]):
            with self.subTest(ids=ids), self.assertRaises(RuntimeError):
                runner.exact(["a"], ids)
        key = "test_visit_mysql.VisitMySQLTest.test_country_name_race"
        runner.check_contract(runner.IDS, runner.exact)
        for name, values in (BASELINE | GUARD).items():
            for bad in ([], values[:-1]):
                ids = deepcopy(runner.IDS)
                ids["scenarios"][name] = bad
                with self.subTest(key=name, bad=bad), self.assertRaises(RuntimeError):
                    runner.check_contract(ids,runner.exact)
                print("REJECT baseline",name,"short" if bad else "empty")
        with self.assertRaises(ValueError):
            runner.unique_keys([(key, []), (key, [])])
        for bad in (None, [], ["g01_add_en"], ["g01_add_en"] * 3,
                    ["g01_add_en","g02_add_ko","unknown"]):
            ids = deepcopy(runner.IDS)
            if bad is None:
                del ids["scenarios"][key]
            else:
                ids["scenarios"][key] = bad
            with self.subTest(registration=bad), self.assertRaises(RuntimeError):
                runner.check_contract(ids, runner.exact)

        for case in ("missing","git","damaged","sha","duplicate","blob"):
            with self.subTest(archive=case), tempfile.TemporaryDirectory() as tmp:
                buf = io.BytesIO()
                with zipfile.ZipFile(buf,"w") as z:
                    z.comment = b"wrong" if case=="sha" else legacy_guard.BASE.encode()
                    z.writestr("db.py", b"changed")
                    if case=="duplicate":
                        z.writestr("DB.py", b"changed")
                responses = [b"unknown" if case=="missing" else legacy_guard.BASE.encode(),
                             subprocess.CalledProcessError(1, "archive") if case=="git" else
                             b"broken" if case=="damaged" else buf.getvalue(), b"original"]
                with patch.object(subprocess,"check_output",side_effect=responses):
                    with self.assertRaisesRegex(RuntimeError,"ENV_ERROR"):
                        legacy_guard.archive_to(Path(tmp))
                print("REJECT archive",case)
        for key in GUARD:
            ids = deepcopy(runner.IDS)
            ids["migration_extra"].remove(key)
            with self.assertRaises(RuntimeError):
                runner.check_contract(ids,runner.exact)

    def test_unittest_results(self):
        # Use real unittest events with a disposable dummy module, no product imports.
        module = MagicMock()
        module.app.config = {"TRAVEL_018_REVIEW_ONLY": False}
        self.assertTrue(runner.correct_mode(module, False))
        with patch.dict(module.app.config,TRAVEL_018_ENABLED=True):
            self.assertFalse(runner.correct_mode(module, False))
        with patch.dict(sys.modules, app=module):
            for fault in ("skip", "subskip", "failure", "error", "missing", "ok"):
                class Probe(unittest.TestCase):
                    def runTest(self):
                        if fault == "skip":
                            self.skipTest("required")
                        if fault == "missing":
                            return
                        with self.subTest(scenario="required"):
                            if fault == "subskip":
                                self.skipTest("required")
                            if fault == "failure":
                                self.fail("injected")
                            if fault == "error":
                                raise ValueError("injected")

                case = Probe()
                key = case.id()
                result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=runner.RequiredResult).run(case)
                with self.subTest(fault=fault), patch.dict(runner.IDS["scenarios"], {key: ["required"]}):
                    if fault == "ok":
                        result.verify([key])
                    else:
                        with self.assertRaises(RuntimeError):
                            result.verify([key])

    def test_edge_completion(self):
        for name, (_, widths) in edge_suite.CASES.items():
            complete = "".join(f"EDGE_OK {w}\n" for w in widths)
            edge_suite.check_output(name, 0, complete)
            for status, output in ((1, complete), (-1, complete), (0, ""), (0, complete * 2),
                                   (0, complete.split("\n", 1)[1])):
                with self.subTest(case=name, exit=status), self.assertRaises(RuntimeError):
                    edge_suite.check_output(name, status, output)

    def test_edge_errors_propagate(self):
        for error in (FileNotFoundError(), subprocess.TimeoutExpired("node", 180), AssertionError()):
            with self.subTest(error=error), redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                with patch.object(edge_suite, "run_case", side_effect=[error, None, None, None]) as run:
                    with self.assertRaises(RuntimeError):
                        runner.run_edge()
                    self.assertEqual(run.call_count, 4)

    def test_parent_rejects_incomplete_or_failed_worker(self):
        signal = "ABORT-WORKER pair failed"
        self.assertTrue(is_abort(signal+"\n"))
        self.assertTrue(is_abort("test_case (module.Class.test_case) ... "+signal+"\r\n"))
        for text in ("debug "+signal, signal+" mentioned", "ABORT-WORKER status", "test_case ... "+signal):
            self.assertFalse(is_abort(text))
        # A current worker failing verify() cannot be compensated by other groups.
        for args in (["runner"], ["runner", "--mode", "current"]):
            with patch.object(sys, "argv", args), patch.object(subprocess, "run"), \
                    patch.object(runner, "supervise", side_effect=lambda group, _: group != "current"), \
                    redirect_stdout(io.StringIO()):
                if len(args) == 1:
                    with self.assertRaises(RuntimeError):
                        runner.main()
                else:
                    self.assertFalse(runner.main())
        for status, markers in ((1, ["COMPLETE edge"]), (0, []), (0, ["COMPLETE current"]),
                                (0, ["COMPLETE edge"] * 2), (0, ["COMPLETE edge"])):
            def fake_process(args, **kwargs):
                proc = MagicMock()
                group = args[args.index("--worker") + 1]
                proc.stdout = markers if group == "edge" else ["COMPLETE " + group]
                proc.wait.return_value = status if group == "edge" else 0
                proc.__enter__.return_value = proc
                return proc

            with self.subTest(status=status, markers=markers), patch.object(sys, "argv", ["runner"]), \
                    patch.object(subprocess, "run"), patch.object(subprocess, "Popen", side_effect=fake_process), \
                    redirect_stdout(io.StringIO()):
                if status == 0 and markers == ["COMPLETE edge"]:
                    self.assertTrue(runner.main())
                else:
                    with self.assertRaises(RuntimeError):
                        runner.main()


if __name__ == "__main__":
    unittest.main(verbosity=2)
