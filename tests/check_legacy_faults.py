"""Negative probes on temporary modules and a disposable server."""
from contextlib import contextmanager
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import run_regression as runner
import legacy_guard

ROOT = runner.ROOT


@contextmanager
def mutation(tmp, name, old, new):
    src = (ROOT/(name+".py")).read_text(encoding="utf8")
    if src.count(old)!=1:
        raise ValueError("Ambiguous mutation: "+old)
    target = tmp/(name+"_mutant.py")
    target.write_text(src.replace(old,new),encoding="utf8")
    spec = importlib.util.spec_from_file_location(target.stem,target)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if name=="app":
        mod.app.template_folder = str(ROOT/"templates")
    yield mod


def main():
    sys.path.insert(1,str(ROOT))
    os.environ.update(TRAVEL_TEST_MYSQL="1",TRAVEL_018_REVIEW_ONLY="0")
    with tempfile.TemporaryDirectory() as tmp, runner.private_mysql(Path(tmp),Path("C:/Program Files/MySQL/MySQL Server 9.7/bin")):
        from test_018_access_guard import AccessGuardTests
        import test_018_access_guard as guards
        tmp = Path(tmp)
        cases = [
            ("port_mismatch", "cache_scope", "db", " or port != conn.port", ""),
            ("case_sensitive", "schema_case", "db", "((1,), (2,))", "((0,), (1,), (2,))"),
            ("case_strict", "schema_case", "db", "if not DB_NAME or schema.lower()", "if True or schema.lower()"),
            ("no_invalidation", "invalidation", "db", "        _verified = set()", "        pass"),
            ("timeout_restore", "probe_timeouts", "db", "conn._read_timeout = conn._write_timeout = None", "pass"),
            ("connect_bound", "probe_timeouts", "db", "connect_timeout=10", "connect_timeout=30"),
            ("io_bound", "probe_timeouts", "db", "read_timeout=10, write_timeout=10", "read_timeout=30, write_timeout=30"),
            ("mapping", "review_metadata", "db", "_require([row[:3]", "_require(True or [row[:3]"),
            ("review_enum", "review_metadata", "db", "_require(cur.fetchone() == (", "_require(True or cur.fetchone() == ("),
            ("status_enum", "review_metadata", "db", "_require(cur.fetchone() in (", "_require(True or cur.fetchone() in ("),
            ("late_publish", "cache_race", "db", "cache.add(key)", "_verified.add(key)"),
            ("marker_only","partial_prepare","db","    objects = dict(cur.fetchall())",
             """    objects = dict(cur.fetchall())
    if "migration_018_state" in objects:
        cur.execute("SELECT stage FROM migration_018_state WHERE stage='data'")
        if cur.fetchone():
            return"""),
            ("cache_mix","cache_scope","db","port, uuid, schema, user, DB_USER","port, DB_USER"),
            ("runtime_gate","post_cutover_unreviewed","db","_check_schema(cur)\n            #",
             "_check_schema(cur)\n                from scripts.migrate_018 import gate\n                gate(conn)\n            #"),
            ("sentinel","review_only","app",'if request.method != "POST":\n        return None\n    for key',
             'if True:\n        return None\n    for key'),
            ("review_write","review_only","app",'{"static","review_visits_018"}','{"static","review_visits_018","add_trip"}'),
        ]
        for label,method,name,old,new in cases:
            with mutation(tmp,name,old,new) as mod, patch.object(guards,name,mod):
                # Do not feed the broken fixture of a failed subtest into later steps.
                result = unittest.TestResult()
                result.failfast = True
                if name=="db":
                    mod.DatabaseCompatibilityError = sys.modules["db"].DatabaseCompatibilityError
                    with patch.object(sys.modules["db"],"get_connection",mod.get_connection):
                        AccessGuardTests("test_"+method).run(result)
                else:
                    AccessGuardTests("test_"+method).run(result)
                if not result.failures or result.errors or result.skipped:
                    raise AssertionError((label,[e[-250:] for _,e in result.errors]))
                if label == "port_mismatch" and "scenario='port'" not in str(result.failures[0][0]):
                    raise AssertionError("Port mutation must fail the port scenario")
                print("DETECTED",label,method,result.failures[0][1].splitlines()[-1][:120],flush=True)
        f = guards.fixtures.Test018ExpandMySQL()
        try:
            f.setUp()
            f.prepare_review_fixture()
            for label, change, expected in [
                ("config", 'sys.modules["config"]=None', "ENV_ERROR"),
                ("port", 'target[1]=3306', "ENV_ERROR"),
                ("missing_signal", 'print_marker=False', "RUNNER_ERROR"),
                ("duplicate_signal", 'print("LEGACY_OK")', "RUNNER_ERROR"),
                ("false_success", 'allow=True', "REGRESSION_FAILURE"),
            ]:
                with temporary_child(tmp,change) as script:
                    with patch.object(legacy_guard,"__file__",str(script)):
                        try:
                            legacy_guard.probe(f.conn)
                        except RuntimeError as exc:
                            if expected not in str(exc):
                                raise
                            print("DETECTED",label,expected,flush=True)
                        else:
                            raise AssertionError(label)
        finally:
            f.doCleanups()


@contextmanager
def temporary_child(tmp, change):
    target = tmp/"guard_child.py"
    src = Path(legacy_guard.__file__).read_text(encoding="utf8")
    if change=="print_marker=False":
        src=src.replace('print("LEGACY_OK")','pass')
    else:
        src=src.replace("    schema, port = target[:2]","    "+change+"\n    schema, port = target[:2]")
    target.write_text(src,encoding="utf8")
    yield target


if __name__=="__main__":
    main()
