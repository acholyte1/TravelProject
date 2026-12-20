"""Set TRAVEL_TEST_MYSQL_BIN to the Windows MySQL bin directory to run."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
BIN = os.getenv("TRAVEL_TEST_MYSQL_BIN")


@unittest.skipUnless(BIN and os.name == "nt", "requires Windows MySQL binaries")
class VisitCountViewsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        pipe = "travel_" + uuid4().hex[:24]
        server = [str(Path(BIN) / "mysqld.exe"), "--no-defaults",
                  "--datadir=" + tmp.name, "--console"]
        subprocess.run(server + ["--initialize-insecure"], check=True)
        process = subprocess.Popen(server + ["--no-monitor", "--skip-networking", "--mysqlx=OFF",
                                             "--named-pipe", "--socket=" + pipe])
        options = ["--no-defaults", "--no-login-paths", "--protocol=PIPE",
                   "--socket=" + pipe, "--user=root", "--skip-password"]
        admin = [str(Path(BIN) / "mysqladmin.exe"), *options]

        def stop():
            try:
                if process.poll() is None:
                    if subprocess.run(admin + ["shutdown"], timeout=20).returncode == 0:
                        process.wait(timeout=20)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()

        self.addCleanup(stop)
        for _ in range(100):
            if process.poll() is not None:
                self.fail("Temporary MySQL exited")
            if subprocess.run(admin + ["ping"], capture_output=True).returncode == 0:
                break
            time.sleep(0.2)
        else:
            self.fail("Temporary MySQL startup timed out")
        self.client = [str(Path(BIN) / "mysql.exe"), *options, "--default-character-set=utf8mb4", "--batch", "--skip-column-names"]
        self.sql("CREATE DATABASE travel_test")
        self.client.append("travel_test")
        for prefix in ("baseline_009", "010_", "011_", "012_"):
            path, = (ROOT / "migrations").glob(prefix + "*.sql")
            self.sql(path.read_text(encoding="utf-8"))

    def check_rollback_views(self, stage):
        query = "SHOW FULL TABLES WHERE Table_type='VIEW'"
        result = None
        try:
            result = subprocess.run(self.client, input=query, encoding="utf-8",
                                    capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout.splitlines(), ["country_region_view\tVIEW"])
        except (AssertionError, subprocess.SubprocessError) as exc:
            outcome = result or exc
            print(f"013 {stage}: {query}, exit={getattr(outcome, 'returncode', None)}, "
                  f"stdout={getattr(outcome, 'stdout', None)!r}, stderr={getattr(outcome, 'stderr', None)!r}",
                  file=sys.stderr)
            for probe in ("SELECT DATABASE(), VERSION(), @@server_uuid, CONNECTION_ID()",
                          query, "SELECT TABLE_NAME FROM information_schema.VIEWS "
                          "WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_NAME",
                          "SHOW CREATE VIEW country_region_view"):
                try:
                    print(f"013 diagnostic {probe}: {self.sql(probe)!r}", file=sys.stderr)
                except subprocess.SubprocessError as error:
                    print(f"013 diagnostic {probe} failed: {type(error).__name__}", file=sys.stderr)
            raise

    def sql(self, query):
        result = subprocess.run(self.client, input=query, encoding='utf-8', stdout=subprocess.PIPE,
                                check=True, timeout=30)
        return [line.split("\t") for line in result.stdout.splitlines()]

    def read_counts(self, entity, step):
        # The Windows CLI occasionally exits 0 with no stdout. Only repeat the
        # read when the independent completion marker is also missing.
        query = (f"SELECT {entity}_id, actual_visit_count, visit_count "
                 f"FROM {entity}_visit_count_view ORDER BY 1; SELECT 'counts_complete';")
        rows = self.sql(query)
        if not rows:
            self.count_retries += 1
            print(f"mysql counts: step={step}, entity={entity}, empty stdout, retry=1/1", file=sys.stderr)
            rows = self.sql(query)
        self.assertEqual(rows[-1:], [["counts_complete"]], "Incomplete mysql client output")
        return rows[:-1]

    def assert_counts(self, entity, step, counts, unlimited):
        rows = self.read_counts(entity, step)
        self.assertEqual(rows, [
            [str(i), str(n), "NULL" if unlimited and i == 1 else str(n)]
            for i, n in enumerate(counts, 1)
        ])

    def report_count_retries(self):
        print(f"mysql counts: total retries={self.count_retries}", file=sys.stderr)

    def test_live_counts(self):
        self.count_retries = 0
        self.addCleanup(self.report_count_retries)
        migration = ROOT / "migrations/013_visit_count_views.sql"
        readiness = (ROOT / "scripts/check_migration_readiness.sql").read_text(encoding="utf-8")
        check = readiness.split("-- B-5.")[1].split("\n", 1)[1].split("-- C.")[0]
        self.assertEqual(self.sql(check), [["travel_test"]])
        self.sql(migration.read_text(encoding="utf-8"))
        self.assertEqual(self.sql(check), [["travel_test"], ["country_visit_count_view", "VIEW"],
                                           ["location_visit_count_view", "VIEW"]])

        def verify(step, counts, unlimited=False):
            for entity in ("country", "location"):
                with self.subTest(step=step, entity=entity):
                    self.assert_counts(entity, step, counts, unlimited)

        self.sql("""
            INSERT INTO country_list (country_id, country_name) VALUES (1,'A'),(2,'B');
            INSERT INTO location_list (location_id,country_id,location_name) VALUES (1,1,'a'),(2,2,'b');
            INSERT INTO trip_list (trip_id,trip_name) VALUES (1,'first'),(2,'second');
        """)
        verify("empty trips", (0, 0))
        self.sql("""
            INSERT INTO trip_country_list (trip_id,country_id) VALUES (1,1),(1,1),(2,1);
            INSERT INTO trip_location_list (trip_id,country_id,location_id) VALUES (1,1,1),(1,1,1),(2,1,1);
        """)
        verify("repeat stays", (2, 0))
        self.sql("UPDATE trip_list SET trip_name='changed', calendar_visible_yn='N' WHERE trip_id=2")
        verify("hidden", (2, 0))
        self.sql("UPDATE trip_list SET is_deleted=1 WHERE trip_id=2")
        verify("soft delete", (1, 0))
        self.sql("UPDATE trip_list SET is_deleted=0 WHERE trip_id=2")
        verify("restore", (2, 0))
        self.sql("""
            UPDATE trip_country_list SET country_id=2 WHERE trip_id=2;
            UPDATE trip_location_list SET country_id=2, location_id=2 WHERE trip_id=2;
        """)
        verify("move visits", (1, 1))
        self.sql("""
            UPDATE country_list SET unlimited_visit_yn='Y', visit_count=NULL WHERE country_id=1;
            UPDATE location_list SET unlimited_visit_yn='Y', visit_count=NULL WHERE location_id=1;
        """)
        verify("unlimited", (1, 1), True)
        self.sql("DELETE FROM trip_country_list WHERE trip_id=1 LIMIT 1;"
                 "DELETE FROM trip_location_list WHERE trip_id=1 LIMIT 1")
        verify("one stay remains", (1, 1), True)
        self.sql("DELETE FROM trip_country_list WHERE trip_id=1;"
                 "DELETE FROM trip_location_list WHERE trip_id=1")
        verify("last stay removed", (0, 1), True)
        self.sql("""
            DELETE FROM trip_list WHERE trip_id=1;
            UPDATE country_list SET unlimited_visit_yn='N', visit_count=9 WHERE country_id=1;
            UPDATE location_list SET unlimited_visit_yn='N', visit_count=9 WHERE location_id=1;
        """)
        verify("physical delete and restore numeric display", (0, 1))

    def test_counts_and_review(self):
        self.sql("""
            INSERT INTO country_list (country_id, country_name, visit_count, unlimited_visit_yn)
            VALUES (1,'A',8,'N'),(2,'B',NULL,'Y'),(3,'C',0,'N'),(4,'D',NULL,'Y');
            INSERT INTO location_list (location_id,country_id,location_name,visit_count,unlimited_visit_yn)
            VALUES (1,1,'a',8,'N'),(2,2,'b',NULL,'Y'),(3,3,'c',0,'N'),(4,4,'d',NULL,'Y');
            UPDATE country_list SET country_name_ko='가' WHERE country_id=1;
            UPDATE location_list SET location_name_ko='서울' WHERE location_id=1;
            INSERT INTO trip_list (trip_id,trip_name,is_deleted,calendar_visible_yn)
            VALUES (1,'first',0,'Y'),(2,'hidden',0,'N'),(3,'deleted',1,'Y');
            INSERT INTO trip_country_list (trip_id,country_id,in_date)
            VALUES (1,1,'2025-01-01'),(1,1,'2025-01-03'),(2,1,NULL),(1,2,NULL),(3,3,NULL);
            INSERT INTO trip_location_list (trip_location_id,trip_id,country_id,location_id)
            VALUES (1,1,1,1),(2,1,1,1),(3,2,3,1),(4,1,2,2),(5,3,1,3);
        """)
        masters = "SELECT * FROM country_list ORDER BY country_id; SELECT * FROM location_list ORDER BY location_id"
        before = self.sql(masters)
        migration = "013_visit_count_views.sql"
        self.sql((ROOT / "migrations" / migration).read_text(encoding="utf-8"))
        expected = [["1","N","2","2"], ["2","Y","1","NULL"],
                    ["3","N","0","0"], ["4","Y","0","NULL"]]
        for entity in ("country", "location"):
            self.assertEqual(self.sql(f"SELECT * FROM {entity}_visit_count_view ORDER BY 1"), expected)
        comparison = self.sql((ROOT / "scripts/compare_visit_counts.sql").read_text(encoding="utf-8"))
        self.assertEqual(comparison[0][:3], ["1", "A", "가"])
        self.assertEqual(comparison[4][:5], ["1", "a", "서울", "A", "가"])
        self.assertEqual([row[-5:] for row in comparison],
                         [["8","2","2","-6","1"], ["NULL","NULL","1","NULL","0"],
                          ["0","0","0","0","0"], ["NULL","NULL","0","NULL","0"]] * 2)
        self.assertEqual(self.sql((ROOT / "scripts/review_visit_mappings.sql").read_text(encoding="utf-8")),
                         [["1","1","2"], ["1","1","2"], ["3","2","1","3"], ["3","2","1","3","1"]])
        rollback = (ROOT / "migrations/rollback" / migration).read_text(encoding="utf-8")
        for attempt in (1, 2):
            self.sql(rollback)
            self.check_rollback_views(f"rollback {attempt}")
        self.assertEqual(self.sql(masters), before)


class CountOutputTest(unittest.TestCase):
    def test_retry_only_completely_missing_stdout(self):
        rows = [["1", "1", "NULL"], ["2", "1", "1"]]
        complete = rows + [["counts_complete"]]
        for first, second, calls, valid in [
            (complete, None, 1, True),
            ([], complete, 2, True),
            ([], [], 2, False),
            ([], rows, 2, False),
            (rows, complete, 1, False),
            (complete[1:], complete, 1, False),
            (complete[-1:], complete, 1, False),
            ([["1", "2", "NULL"], *complete[1:]], complete, 1, False),
        ]:
            with self.subTest(first=first, second=second):
                case = VisitCountViewsTest("test_live_counts")
                case.count_retries = 0
                case.sql = Mock(side_effect=[first, second])
                with patch("sys.stderr") as diagnostics:
                    if valid:
                        case.assert_counts("country", "unlimited", (1, 1), True)
                    else:
                        with self.assertRaises(AssertionError):
                            case.assert_counts("country", "unlimited", (1, 1), True)
                    case.report_count_retries()
                self.assertEqual(case.sql.call_count, calls)
                self.assertEqual(case.count_retries, calls - 1)
                diagnostics.write.assert_any_call(f"mysql counts: total retries={calls - 1}")


if __name__ == "__main__":
    unittest.main()
