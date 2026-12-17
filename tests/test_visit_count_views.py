"""Set TRAVEL_TEST_MYSQL_BIN to the Windows MySQL bin directory to run."""
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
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
        self.client = [str(Path(BIN) / "mysql.exe"), *options, "--batch", "--skip-column-names"]
        self.sql("CREATE DATABASE travel_test")
        self.client.append("travel_test")
        for prefix in ("baseline_009", "010_", "011_", "012_"):
            path, = (ROOT / "migrations").glob(prefix + "*.sql")
            self.sql(path.read_text(encoding="utf-8"))

    def sql(self, query):
        result = subprocess.run(self.client, input=query, text=True, stdout=subprocess.PIPE,
                                check=True, timeout=30)
        return [line.split("\t") for line in result.stdout.splitlines()]

    def test_counts_and_review(self):
        self.sql("""
            INSERT INTO country_list (country_id, country_name, visit_count, unlimited_visit_yn)
            VALUES (1,'A',8,'N'),(2,'B',NULL,'Y'),(3,'C',0,'N'),(4,'D',NULL,'Y');
            INSERT INTO location_list (location_id,country_id,location_name,visit_count,unlimited_visit_yn)
            VALUES (1,1,'a',8,'N'),(2,2,'b',NULL,'Y'),(3,3,'c',0,'N'),(4,4,'d',NULL,'Y');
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
        self.sql((ROOT / "migrations" / migration).read_text())
        expected = [["1","N","2","2"], ["2","Y","1","NULL"],
                    ["3","N","0","0"], ["4","Y","0","NULL"]]
        for entity in ("country", "location"):
            self.assertEqual(self.sql(f"SELECT * FROM {entity}_visit_count_view ORDER BY 1"), expected)
        comparison = self.sql((ROOT / "scripts/compare_visit_counts.sql").read_text())
        self.assertEqual([row[3:] for row in comparison],
                         [["8","2","2","1"], ["NULL","NULL","1","0"],
                          ["0","0","0","0"], ["NULL","NULL","0","0"]] * 2)
        self.assertEqual(self.sql((ROOT / "scripts/review_visit_mappings.sql").read_text()),
                         [["1","1","2"], ["1","1","2"], ["3","2","1","3"], ["3","2","1","3","1"]])
        rollback = (ROOT / "migrations/rollback" / migration).read_text()
        self.sql(rollback)
        self.sql(rollback)
        self.assertEqual(self.sql("SHOW FULL TABLES WHERE Table_type='VIEW'"), [["country_region_view","VIEW"]])
        self.assertEqual(self.sql(masters), before)


if __name__ == "__main__":
    unittest.main()
