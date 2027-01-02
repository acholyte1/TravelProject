"""Negative diagnostics, outside the 287-test inventory. Only disposable test copies are edited."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest

import run_regression as runner
from coverage_contract import PREFIX

MYSQL = Path("C:/Program Files/MySQL/MySQL Server 9.7/bin")
HERE = Path(__file__).resolve()
# label, method, test module, exact replacement in temporary test input/observation, evidence
FAULTS = [
    ("E1-sql","purpose_lineage","coverage_metrics","ORDER BY 1\"),\n                                 list(enumerate(expected",
     "ORDER BY 1\")[:3]+[(4,'WORK')]+self.sql('SELECT trip_location_id,purpose FROM trip_location_purpose_view WHERE trip_location_id=5'),\n                                 list(enumerate(expected","AssertionError"),
    ("E1-parent","purpose_lineage","coverage_metrics","effective_purpose(\"TRIP\", v, first if p == 1 else None)",
     "effective_purpose('TRIP', first if p==1 else v, v)","AssertionError"),
    ("E1-shared","purpose_lineage","coverage_metrics",'self.assertEqual([effective_purpose("TRIP", v,',
     """wrong_sql = self.sql("SELECT trip_location_id,IF(trip_location_id=4,'WORK',purpose) FROM trip_location_purpose_view ORDER BY 1")
                wrong_py = [effective_purpose("TRIP", v, first if p==1 else ("WORK" if p is None else None)) for p,v in links]
                self.assertEqual([x[1] for x in wrong_sql], wrong_py)
                self.assertEqual([x[1] for x in wrong_sql], expected)
                self.assertEqual([effective_purpose("TRIP", v,""","AssertionError"),
    ("E2-priority","status_ladder","coverage_metrics","result = build_dashboard(deepcopy(source), filters)",
     """result = build_dashboard(deepcopy(source), filters)
            if status == 'LIFE':
                for item in result['status_counts']:
                    item['cities'] = int(item['code']=='WORK')""","AssertionError"),
    ("E3-count","event_units","coverage_metrics",'rows = rank["finite"] + rank["unlimited"]',
     'rows = rank["finite"] + rank["unlimited"]\n                rows[0]["count"]=4',"AssertionError"),
    ("E3-units","event_units","coverage_metrics",'rows = rank["finite"] + rank["unlimited"]',
     'rows = rank["finite"] + rank["unlimited"]\n                if kind=="city": rows[0]["revisit_events"]=rows[0]["count"]',"AssertionError"),
    ("E4-first","scope_first_and_status","coverage_metrics","if new is not None:",
     "if filters.get('year')==2023: result['years'][0]['new_countries']=1\n                if new is not None:","AssertionError"),
    ("E5-hidden","visibility_and_pick","coverage_metrics","build_dashboard(deepcopy(source), filters)",
     "build_dashboard(deepcopy(source), dict(filters,calendar_only=False))","AssertionError"),
    ("G01-02-missing","country_name_race","coverage_races",'with self.subTest(scenario="g02_edit_ko"):','if False:',"Missing=Counter({'g02_edit_ko'"),
    ("G02-bypass","country_name_race","coverage_races",'self.duplicate(country("Beta"',
     "from unittest.mock import patch as mock\n            p=mock('repositories.masters.lock_country_names',return_value=True)\n            p.start()\n            self.addCleanup(p.stop)\n            self.duplicate(country(\"Beta\"","TimeoutError: name"),
    ("G03-duplicate","city_name_race","coverage_races",'self.duplicate(city(en,ko),city(other,alt))',
     "with patch('repositories.masters.location_name_exists',return_value=False): self.duplicate(city(en,ko),city(other,alt))","AssertionError"),
    ("G04-scope","city_name_by_country","coverage_races",'self.codes(self.pair(city("X"),city("X",cid=2),"parallel"),302,302)',
     'with patch("repositories.masters.location_name_exists",side_effect=lambda cur,cid,*args,**kw: cid==2): self.codes(self.pair(city("X"),city("X",cid=2),"parallel"),302,302)',"AssertionError"),
    ("G05-lock","city_rename_race","coverage_locks","n = execute(statement, params)",
     """if 'FROM country_list WHERE country_id' in sql and sql.endswith('FOR UPDATE'):
                        statement = statement.replace('FOR UPDATE','')
                        sql = sql.replace('FOR UPDATE','')
                    n = execute(statement, params)""","AssertionError"),
    ("G09-order","trip_and_visit_purpose_race","coverage_locks","trace.append((sql, params))",
     """trace.append((sql, params))
                if sql.endswith('FOR UPDATE') and len(trace)>1 and 'FROM country_list' in sql and 'FROM country_list' in trace[-2][0]:
                    trace[-2:] = trace[-2:][::-1]""","AssertionError"),
    ("G10-lock","review_delete_race","coverage_races",'d,r = self.pair(delete,review,kind+"_list")',
     """from repositories import locks as product
                            original = product.lock_018_destinations
                            from flask import request as current
                            def omit(*args):
                                if current.endpoint != 'review_visits_018': original(*args)
                            with patch('repositories.locks.lock_018_destinations',omit): d,r = self.pair(delete,review,kind+"_list")""","TimeoutError: row"),
    ("G10-failure","review_delete_race","coverage_races",'self.codes([d,r],200,409)',
     'if kind=="location": r.status_code=422\n                            self.codes([d,r],200,409)',"AssertionError"),
    ("G11-key","city_add_serializes_country_delete","test_visit_mysql",
     'self.sql("SELECT trip_id,country_id,trip_country_id FROM trip_location_list")',
     '[(1,1,999)]',"AssertionError"),
    ("G12-stale","order_visit_edit_race","coverage_races","self.codes(self.pair(edit,order),200,409)",
     "a,b=self.pair(edit,order)\n                    b.status_code=200\n                    self.codes([a,b],200,409)","AssertionError"),
    ("G13-skip","parent_lock_timeout_rolls_back_and_preserves_add_input","test_visit_mysql",
     'scenario=kind+"_timeout_retry"):', 'scenario=kind+"_timeout_retry"):\n                if kind=="city": self.skipTest("forced subskip")',"skip=1"),
    ("G13-partial","city_order","test_visit_mysql","cursor.execute(query, params[0])",
     "cursor.execute(query, params[0])\n            cursor.connection.commit()","AssertionError"),
    ("G14-message","country_duplicate_feedback","coverage_races","self.assertIn(COUNTRY,response.text)",
     "if code: response.set_data('map-only')\n                self.assertIn(COUNTRY,response.text)","AssertionError"),
    ("worker-error","city_name_race","coverage_locks","self.pause(self.ready, self.release)\n            if self.cancel",
     "raise RuntimeError('injected worker failure')\n            if self.cancel","injected worker failure"),
    ("worker-timeout","city_name_race","coverage_locks","self.release.set()\n                if self.inspect:",
     "self.wait(threading.Event(),.1)\n                if self.inspect:","missing synchronization signal"),
    ("instrumentation","city_name_race","coverage_locks",'!= (("YES",),)', '!= (("DISABLED",),)',"Required MySQL lock instrumentation unavailable"),
]

def child(case):
    label, method, module, before, after, evidence = case
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        source = (HERE.parent / (module+".py")).read_text(encoding="utf8")
        if source.count(before)!=1:
            raise ValueError("mutation not unique: "+label)
        temp = root / (module+".py")
        temp.write_text(source.replace(before,after),encoding="utf8")
        sys.path[:0]=[folder,str(runner.ROOT)]
        os.environ.update(TRAVEL_TEST_MYSQL="1",TRAVEL_018_REVIEW_ONLY="0")
        # test_visit_mysql locates migration files relative to its own file.
        if module=="test_visit_mysql":
            temp.write_text(temp.read_text(encoding="utf8").replace(
                'Path(__file__).resolve().parents[1]',f'Path({str(runner.ROOT)!r})'),encoding="utf8")
        with runner.private_mysql(root,MYSQL):
            from coverage_locks import preflight
            preflight()
            from test_visit_mysql import VisitMySQLTest
            if Path(sys.modules[module].__file__)!=temp:
                raise RuntimeError("wrong source")
            test = VisitMySQLTest("test_"+method)
            result = unittest.TextTestRunner(resultclass=runner.RequiredResult,verbosity=2).run(unittest.TestSuite([test]))
            result.verify([PREFIX+method])
    print("COMPLETE current")


def manifest_checks():
    key = PREFIX+"country_name_race"
    for label in ("delete","empty","shrink","duplicate","replace","method"):
        ids = deepcopy(runner.IDS)
        values = ids["scenarios"][key]
        if label=="delete":
            del ids["scenarios"][key]
        elif label=="empty":
            values.clear()
        elif label=="shrink":
            values.pop()
        elif label=="duplicate":
            values[1]=values[0]
        elif label=="replace":
            values[1]="wrong"
        else:
            ids["current_extra"].remove(key)
        try:
            runner.check_contract(ids,runner.exact)
        except RuntimeError as exc:
            print("REJECT manifest",label,exc)
        else:
            raise AssertionError(label)


def probe(label,cmd,needle,timeout=50):
    output = io.StringIO()
    started = time.monotonic()
    with redirect_stdout(output):
        ok = runner.supervise("current",MYSQL,command=cmd,timeout=timeout)
    log = output.getvalue()
    if ok or needle not in log or "COMPLETE current" in log or "CLEANUP scratch removed" not in log:
        print(log[-2000:])
        raise AssertionError(label)
    ports = re.findall(r"loopback:(\d+)",log)
    if len(ports)!=1:
        raise AssertionError("missing disposable server")
    with socket.socket() as sock:
        sock.settimeout(1)
        if sock.connect_ex(("127.0.0.1",int(ports[0])))==0:
            raise AssertionError("server still active")
    lines = [line for line in log.splitlines() if needle in line]
    if label=="force":
        print(*[line for line in log.splitlines() if line.startswith(("taskkill","FORCED"))])
    print("DETECTED",label,lines[0][:190],f"elapsed={time.monotonic()-started:.2f}s",
          "group=False port closed scratch removed",flush=True)
    return log


def hung():
    with tempfile.TemporaryDirectory() as folder,runner.private_mysql(Path(folder),MYSQL):
        child = subprocess.Popen([sys.executable,"-c","import time; time.sleep(180)"])
        print("DESCENDANT",child.pid,flush=True)
        time.sleep(180)


def terminated(pid):
    import ctypes
    from ctypes import wintypes as win
    from worker_guard import api, checked
    # A retained handle can keep a terminated process object accessible.
    handle = api("OpenProcess", win.HANDLE, win.DWORD, win.BOOL, win.DWORD)(0x100000, False, pid)
    if not handle:
        error = ctypes.get_last_error()
        if error == 87:  # ERROR_INVALID_PARAMETER: PID no longer exists
            return True
        raise ctypes.WinError(error)
    try:
        state = api("WaitForSingleObject", win.DWORD, win.HANDLE, win.DWORD)(handle, 0)
        if state == 0xFFFFFFFF:
            raise ctypes.WinError(ctypes.get_last_error())
        return state == 0
    finally:
        checked(api("CloseHandle", win.BOOL, win.HANDLE)(handle))


def main():
    if len(sys.argv)>1 and sys.argv[1]=="--inject":
        child(FAULTS[int(sys.argv[2])])
        return
    if sys.argv[1:]==["--hung"]:
        hung()
        return
    manifest_checks()
    base = [sys.executable,"-B","-u","-X","utf8",str(HERE)]
    failures = []
    for index,case in enumerate(FAULTS):
        if len(sys.argv)==1 or case[0] in sys.argv[1:]:
            try:
                probe(case[0],base+["--inject",str(index)],case[-1])
            except AssertionError:
                failures.append(case[0])
    if len(sys.argv)==1 or "force" in sys.argv[1:]:
        log = probe("force",base+["--hung"],"TIMEOUT current",timeout=18)
        pid = int(re.search(r"DESCENDANT (\d+)",log)[1])
        if terminated(os.getpid()):
            raise AssertionError("live process classified as terminated")
        if not terminated(pid):
            raise AssertionError("child remained")
        print("descendant gone",pid)
    if failures:
        raise AssertionError(failures)


if __name__=="__main__":
    main()
