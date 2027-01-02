"""Independent mutations in temporary source copies. Never connect outside private_mysql."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

import run_regression as runner
from coverage_contract import PREFIX

VIEW = "migrations/018_summary_views.sql"
APP = "app.py"
# A mutation must fail at the nominated behavior, not during import or schema setup.
CASES = [
    ("M01-life",VIEW,"WHEN 'LIFE' THEN 4","WHEN 'LIFE' THEN 2","status_ladder","AssertionError"),
    ("M02-parent",VIEW,"v.visit_purpose,p.visit_purpose,t.trip_type","v.visit_purpose,t.trip_type","purpose_lineage","AssertionError"),
    ("M03-pick",VIEW,"OR COALESCE(p.city_pick,0)=1","","status_ladder","AssertionError"),
    ("M04-delete",VIEW,"WHERE t.is_deleted=0","WHERE 1=1","visibility_and_pick","AssertionError"),
    ("M05-first","dashboard_018.py","first=first_groups(raw)","first=first_groups(selected)","scope_first_and_status","AssertionError"),
    ("M06-name","repositories/masters.py","SELECT GET_LOCK('TravelProject.country_add', 5)","SELECT 1","country_global_lock","TimeoutError: name"),
    ("M07-country","repositories/masters.py","SELECT country_id FROM country_list WHERE country_id = %s FOR UPDATE",
     "SELECT country_id FROM country_list WHERE country_id = %s","city_name_race","AssertionError"),
    ("M08-review","services/reviews.py",'locks.lock_018_destinations(cursor,kind,[target["target"]])',"pass","review_delete_race","TimeoutError: row"),
    ("M09-delete","services/visits.py",'locks.lock_018_destinations(cursor,kind,[dest["target"]])',"pass","review_delete_race","TimeoutError: row"),
    ("M10-order","repositories/locks.py","for ident in sorted(set(ids)):","for ident in sorted(set(ids),reverse=True):",
     "trip_and_visit_purpose_race","AssertionError"),
    ("M11-version","services/visits.py",'if version != body["version"]:',"if False:","order_visit_edit_race","AssertionError"),
    ("M12-isolation","repositories/locks.py","SET TRANSACTION ISOLATION LEVEL READ COMMITTED",
     "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ","review_delete_race","IntegrityError: (1452"),
    ("R10-view-mix",VIEW,"a.location_id=m.location_id","a.location_id=1","event_units","AssertionError"),
    ("R10-python-mix","dashboard_018.py","visits=arrivals[ident]","visits=arrivals[1]","event_units","AssertionError"),
    ("R9-omit","tests/test_visit_mysql.py",'(("Y", None), ("N", 77))','(("Y", None),)',
     "country_edit_preserves_unlimited","Missing=Counter({'N'"),
    ("R7-wrong-error","tests/coverage_races.py",'errors = [value for stmt,value in trace if stmt=="error"]',
     'errors = [1205] if not populated else [value for stmt,value in trace if stmt=="error"]',
     "city_name_by_country","[1205] != [1213]"),
    ("R7-extra-row","tests/coverage_races.py","self.assertEqual(rows,saved)",
     "self.assertEqual(rows+[(999,)],saved)","city_name_by_country","AssertionError: Lists differ"),
]


def run_case(index):
    label, path, old, new, method, _ = CASES[index]
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        source = (runner.ROOT / path).read_text(encoding="utf8")
        assert old in source
        print("MUTATE", label, path, repr(old), source.count(old), flush=True)
        if path.startswith(("repositories/", "services/")):
            import shutil
            package = Path(path).parent
            shutil.copytree(runner.ROOT / package, root / package, ignore=shutil.ignore_patterns("__pycache__"))
        target = root / path
        target.parent.mkdir(exist_ok=True)
        target.write_text(source.replace(old,new),encoding="utf8")
        sys.path[:0] = [str(root),str(root/"tests"),str(runner.ROOT)]
        os.environ.update(TRAVEL_TEST_MYSQL="1", TRAVEL_018_REVIEW_ONLY="0")
        with runner.private_mysql(root,Path("C:/Program Files/MySQL/MySQL Server 9.7/bin")):
            from test_visit_mysql import VisitMySQLTest
            if path==VIEW:
                from scripts import migrate_018_data
                migrate_018_data.ROOT = root
            else:
                name = path[:-3].replace("/", ".") if path.startswith(("repositories/", "services/")) else target.stem
                module = sys.modules[name]
                assert Path(module.__file__)==target
                if path==APP:
                    module.app.template_folder = str(runner.ROOT/"templates")
                if label=="R9-omit":
                    module.__file__ = str(runner.ROOT/path)  # fixture's migrations are repository-relative
            result = unittest.TextTestRunner(verbosity=2,resultclass=runner.RequiredResult).run(
                unittest.TestSuite([VisitMySQLTest("test_"+method)]))
            result.verify([PREFIX+method])


def main():
    if sys.argv[1:2]==["--child"]:
        run_case(int(sys.argv[2]))
        return
    print(sys.version)
    failures = []
    for index,(label,path,_,_,method,needle) in enumerate(CASES):
        if len(sys.argv)>1 and label not in sys.argv[1:]:
            continue
        result = subprocess.run([sys.executable,"-B","-u","-X","utf8",str(Path(__file__).resolve()),"--child",str(index)],
                                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding="utf8",timeout=55)
        lines = result.stdout.splitlines()
        evidence = [line for line in lines if needle in line]
        if label.startswith("R10-") and not any("scenario='distinct_destinations'" in line for line in lines):
            evidence = []
        if result.returncode!=0 and evidence and "Ran 1 test" in result.stdout:
            print("DETECTED",label,path,method,"exit",result.returncode,evidence[0][:170],flush=True)
        else:
            print("NOT DETECTED",label,result.stdout[-1400:],flush=True)
            failures.append(label)
    if failures:
        raise AssertionError(failures)


if __name__=="__main__":
    main()
