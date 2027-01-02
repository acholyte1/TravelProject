"""Exercise real db.get_connection against disposable MySQL only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import pymysql
COLUMNS = ("trip_country_id","map_code","trip_type","country_purpose","location_purpose","country_pick","location_pick")
VIEWS = ("trip_country_purpose_view","trip_location_purpose_view","country_visit_purpose_union_view",
         "country_visit_summary_view","location_visit_summary_view","country_visit_count_view",
         "location_visit_count_view","country_region_view")
REVIEW = dict(kind="country", life_visit_id=1, ordinary_visit_id=2, state="confirmed_duplicate")


def restart():
    # No Python patches or credentials inherited from the parent's app.
    port, schema, server, password = json.load(sys.stdin)
    if port == 3306 or not schema.startswith("travel_018_test_"):
        raise RuntimeError("Not a fixture")
    os.environ.update(DB_HOST="127.0.0.1", DB_NAME=schema, DB_USER="root", DB_PASSWORD=password,
                      PYTHON_DOTENV_DISABLED="1", TRAVEL_018_REVIEW_ONLY="0")
    connect = pymysql.connect

    def local(**kw):
        if kw["host"] != "127.0.0.1" or kw["database"] != schema:
            raise RuntimeError("Unexpected target")
        conn = connect(port=port, **kw)
        with conn.cursor() as c:
            c.execute("SELECT @@server_uuid")
            if c.fetchone() != (server,):
                raise RuntimeError("Server mismatch")
        return conn

    pymysql.connect = local
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    import app as application
    import db as database
    with patch.object(database, "_check_schema", wraps=database._check_schema) as check:
        response = application.app.test_client().get("/dashboard")
        print(response.status_code, check.call_count)


if __name__ == "__main__" and sys.argv[1:] == ["--restart"]:
    restart()
    raise SystemExit


import app
import db
import test_018_expand_mysql as fixtures
from scripts import migrate_018
from scripts.migrate_018_expand import apply_expand

class AccessGuardTests(unittest.TestCase):
    def fixture(self):
        if not getattr(pymysql.connect,"disposable_port",None):
            self.fail("Private MySQL required")
        f = fixtures.Test018ExpandMySQL()
        self.addCleanup(f.doCleanups)
        f.setUp()
        return f

    def setUp(self):
        self.f = self.fixture()
        self.start = patch.object(db,"DB_NAME",self.f.schema)
        self.start.start()
        self.addCleanup(self.start.stop)
        self.addCleanup(db._verified.clear)
        db._verified.clear()
        self.client = app.app.test_client()
        if self._testMethodName not in ("test_unconverted","test_partial_prepare","test_transaction_boundary"):
            self.f.prepare_review_fixture()

    def sql(self, query, args=()):
        with self.f.conn.cursor() as c:
            c.execute(query,args)
            return c.fetchall()

    def ready(self):
        self.sql("""INSERT INTO trip_country_review(life_visit_id,ordinary_visit_id,life_trip_id,
                   ordinary_trip_id,country_id,state) VALUES(1,2,1,2,1,'confirmed_duplicate')""")
        self.assertTrue(migrate_018.gate(self.f.conn)["cutover_allowed"])

    def access(self):
        with db.get_connection() as con, con.cursor() as c:
            c.execute("SELECT DATABASE()")
            self.assertEqual(c.fetchone(),(self.f.schema,))

    def blocked(self, reason="incomplete"):
        db._verified.clear()
        before = self.sql("SELECT * FROM trip_list ORDER BY trip_id")
        with self.assertRaises(db.DatabaseCompatibilityError) as result:
            db.get_connection()
        self.assertEqual(result.exception.args,(reason,))
        self.assertFalse(db._verified)
        self.assertEqual(self.client.post("/trips/add",data=dict(trip_name="blocked",
                         in_date="2024-01-01",out_date="2024-01-03")).status_code,503)
        with patch.dict(app.app.config,TRAVEL_018_REVIEW_ONLY=True):
            self.assertEqual(self.client.post("/dashboard/reviews",data=REVIEW).status_code,503)
        self.assertEqual(before,self.sql("SELECT * FROM trip_list ORDER BY trip_id"))

    def test_schema_case(self):
        policy = "SELECT @@lower_case_table_names"
        mode = self.sql(policy)[0][0]
        print("isolated lower_case_table_names", mode)
        original = pymysql.cursors.Cursor.execute
        calls = []

        def observe(cur, query, *args, **kwargs):
            if query == policy:
                calls.append(query)
            return original(cur, query, *args, **kwargs)

        with patch.object(pymysql.cursors.Cursor, "execute", observe):
            with self.subTest(scenario="exact"):
                self.access()
                self.assertFalse(calls)
            with self.subTest(scenario="windows"), patch.object(db, "DB_NAME", self.f.schema.upper()):
                self.assertEqual(mode, 1)
                self.assertEqual(self.client.get("/dashboard").status_code, 200)
                self.assertEqual(calls, [policy])
                self.assertEqual(len(db._verified), 1)
        # Keep the real connection and cached identity. Simulate other server policies.
        with self.f.conn.cursor() as c:
            c.execute("SELECT @@server_uuid, DATABASE(), CURRENT_USER(), @@port")
            identity = c.fetchone()
        for key, value in (("sensitive", 0), ("preserving", 2), ("unknown", 3), ("different", 1)):
            target = self.f.schema.upper() if key != "different" else self.f.schema + "_other"
            with self.subTest(scenario=key), patch.object(db, "DB_NAME", target), patch.object(
                    pymysql.cursors.Cursor, "fetchone", side_effect=[identity, (value,)]) as fetch:
                if value == 2:
                    db._verify(self.f.conn)
                else:
                    with self.assertRaisesRegex(db.DatabaseCompatibilityError, "target"):
                        db._verify(self.f.conn)
                self.assertEqual(fetch.call_count, 1 if key == "different" else 2)

    def test_invalidation(self):
        with patch.object(db, "_check_schema", wraps=db._check_schema) as check:
            self.access()
            for code in (1054, 1146, 1356, 2003, 2006, 2013, 1062):
                with self.subTest(scenario=str(code)):
                    prior = check.call_count
                    db.invalidate_on_error(pymysql.OperationalError(code, "probe"))
                    self.assertEqual(bool(db._verified), code == 1062)
                    self.access()
                    self.assertEqual(check.call_count, prior + int(code != 1062))

    def test_probe_timeouts(self):
        connect = pymysql.connect
        for key in ("cold", "cached"):
            with self.subTest(scenario=key), patch.object(pymysql, "connect", wraps=connect) as start, patch.object(
                    db, "_verify", wraps=db._verify) as probe:
                from unittest.mock import DEFAULT

                def before(conn):
                    self.assertEqual((conn._read_timeout, conn._write_timeout), (10, 10))
                    return DEFAULT
                probe.side_effect = before
                with db.get_connection() as conn:
                    probe.assert_called_once_with(conn)
                    self.assertEqual(start.call_args.kwargs["connect_timeout"], 10)
                    self.assertIsNone(conn._read_timeout)
                    self.assertIsNone(conn._write_timeout)

    def test_review_metadata(self):
        # Alter only the metadata returned to the guard, never the underlying schema.
        one = pymysql.cursors.Cursor.fetchone
        many = pymysql.cursors.Cursor.fetchall
        for kind in ("country", "location"):
            for variant in ("life", "ordinary", "state", "status"):
                key = kind + "_" + variant
                changed = []

                def alter_one(cur):
                    row = one(cur)
                    sql = cur._executed
                    if "COLUMN_TYPE" in sql and (
                        (variant == "state" and f"'trip_{kind}_review'" in sql and "'state'" in sql) or
                        (variant == "status" and f"'{kind}_list'" in sql and "'visit_status'" in sql)
                    ):
                        changed.append(key)
                        return ("enum('unreviewed')",) + row[1:]
                    return row

                def alter_many(cur):
                    rows = many(cur)
                    if f"'fk_018_{kind}_{variant}_review'" in cur._executed:
                        changed.append(key)
                        return (("wrong_visit_id",) + rows[0][1:],) + rows[1:]
                    return rows

                with self.subTest(scenario=key), patch.object(pymysql.cursors.Cursor, "fetchone", alter_one), patch.object(
                        pymysql.cursors.Cursor, "fetchall", alter_many):
                    with self.assertRaisesRegex(db.DatabaseCompatibilityError, "incomplete"):
                        with db.get_connection():
                            pass
                    self.assertEqual(changed, [key])
                    self.assertFalse(db._verified)

    def test_cache_race(self):
        from threading import Event
        rollback = pymysql.connections.Connection.rollback
        for key in ("cold", "cached"):
            db._verified.clear()
            if key == "cached":
                self.access()
            reached, resume = Event(), Event()

            def paused(conn):
                rollback(conn)
                reached.set()
                if not resume.wait(10):
                    raise TimeoutError("cache publication barrier")

            with self.subTest(scenario=key), patch.object(db, "_check_schema", wraps=db._check_schema) as check:
                with ThreadPoolExecutor(1) as pool, patch.object(pymysql.connections.Connection, "rollback", paused):
                    first = pool.submit(self.access)
                    try:
                        self.assertTrue(reached.wait(10))
                        db.invalidate_on_error(pymysql.OperationalError(1146, "probe"))
                    finally:
                        resume.set()
                    first.result(timeout=15)
                self.assertFalse(db._verified)
                self.assertEqual(check.call_count, int(key == "cold"))
                self.access()
                self.assertEqual(check.call_count, 1 + int(key == "cold"))

    def test_unconverted(self):
        with self.subTest(scenario="original"):
            self.blocked("unconverted")
        with self.subTest(scenario="links"):
            self.sql((fixtures.ROOT/"migrations/019_trip_url.sql").read_text(encoding="utf8"))
            self.blocked("unconverted")

    def test_partial_prepare(self):
        with self.subTest(scenario="marker_only"):
            self.sql("CREATE TABLE migration_018_state(stage VARCHAR(32) PRIMARY KEY,completed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)")
            self.sql("INSERT INTO migration_018_state(stage) VALUES('data')")
            self.blocked()
            self.sql("DROP TABLE migration_018_state")
        with self.subTest(scenario="expand"):
            with self.f.conn.cursor() as c:
                apply_expand(c)
            self.blocked()
        with self.subTest(scenario="before_views"):
            from scripts.migrate_018_data import create_views
            with patch("scripts.migrate_018_data.create_views"):
                self.f.prepare_review_fixture()
            self.blocked()
            with self.f.conn.cursor() as c:
                create_views(c)
        with self.subTest(scenario="empty_state"):
            self.sql("DELETE FROM migration_018_state")
            self.blocked()

    @contextmanager
    def renamed(self, name):
        self.sql(f"RENAME TABLE {name} TO omitted")
        try:
            yield
        finally:
            self.sql(f"RENAME TABLE omitted TO {name}")

    def test_column_contract(self):
        for table in ("country_list","location_list","trip_country_list","trip_location_list",
                      "trip_country_review","trip_location_review","migration_018_state","trip_list"):
            with self.subTest(scenario=table), self.renamed(table):
                with self.assertRaises(db.DatabaseCompatibilityError):
                    db.get_connection()
        for key,col in zip(COLUMNS,db.COLUMNS,strict=True):
            with self.subTest(scenario=key):
                self.sql(f"ALTER TABLE {col.table} RENAME COLUMN {col.name} TO omitted")
                try:
                    self.blocked()
                finally:
                    self.sql(f"ALTER TABLE {col.table} RENAME COLUMN omitted TO {col.name}")
        with self.subTest(scenario="default"):
            self.sql("ALTER TABLE country_list ALTER COLUMN pick_yn SET DEFAULT 'Y'")
            self.blocked()
            self.sql("ALTER TABLE country_list ALTER COLUMN pick_yn SET DEFAULT 'N'")
        with self.subTest(scenario="type"):
            self.sql("ALTER TABLE migration_018_state MODIFY completed_at DATE NOT NULL")
            self.blocked()

    def test_view_contract(self):
        for view in VIEWS:
            with self.subTest(scenario=view), self.renamed(view):
                self.blocked()
        with self.subTest(scenario="wrong_kind"), self.renamed("country_region_view"):
            self.sql("CREATE TABLE country_region_view(id INT)")
            self.blocked()
            self.sql("DROP TABLE country_region_view")
        with self.subTest(scenario="output"):
            self.sql("CREATE OR REPLACE VIEW country_region_view AS SELECT 1 AS country_id")
            self.blocked()

    def test_relation_contract(self):
        for table,index in (("country_list","uq_018_map_code"),("trip_country_list","uq_018_country_parent"),
                            ("trip_location_list","uq_018_location_review_parent")):
            with self.subTest(scenario=index):
                self.sql(f"ALTER TABLE {table} RENAME INDEX {index} TO omitted")
                try:
                    self.blocked()
                finally:
                    self.sql(f"ALTER TABLE {table} RENAME INDEX omitted TO {index}")
        for kind in ("country","location"):
            table = f"trip_{kind}_review"
            with self.subTest(scenario=kind+"_pk"):
                self.sql(f"ALTER TABLE {table} DROP PRIMARY KEY, ADD PRIMARY KEY(ordinary_visit_id,life_visit_id)")
                self.blocked()
                self.sql(f"ALTER TABLE {table} DROP PRIMARY KEY, ADD PRIMARY KEY(life_visit_id,ordinary_visit_id)")
            for role in ("life","ordinary"):
                name = f"fk_018_{kind}_{role}_review"
                suffix = ",location_id" if kind=="location" else ""
                relation = (f"ADD CONSTRAINT {name} FOREIGN KEY({role}_visit_id,{role}_trip_id,country_id{suffix}) "
                            f"REFERENCES trip_{kind}_list(trip_{kind}_id,trip_id,country_id{suffix})")
                with self.subTest(scenario=name):
                    self.sql(f"ALTER TABLE {table} DROP FOREIGN KEY {name}")
                    self.sql(f"ALTER TABLE {table} {relation}")
                    self.blocked()
                    self.sql(f"ALTER TABLE {table} DROP FOREIGN KEY {name}")
                    self.sql(f"ALTER TABLE {table} {relation} ON DELETE CASCADE")
        with self.subTest(scenario="parent"):
            self.sql("ALTER TABLE trip_location_list DROP FOREIGN KEY fk_018_location_country_visit")
            self.blocked()

    def test_post_cutover_unreviewed(self):
        self.ready()
        with self.subTest(scenario="before"):
            self.access()
        self.sql("DELETE FROM trip_country_review")
        self.assertFalse(migrate_018.gate(self.f.conn)["cutover_allowed"])
        db._verified.clear()
        with self.subTest(scenario="after"), patch.object(migrate_018,"gate",side_effect=AssertionError):
            self.assertEqual(self.client.get("/dashboard").status_code,200)
            self.assertEqual(self.client.get("/dashboard/reviews").status_code,200)
            r=self.client.post("/trips/add",data=dict(trip_name="allowed",in_date="2024-01-02",out_date="2024-01-03"))
            self.assertEqual(r.status_code,302)
            self.assertEqual(self.sql("SELECT COUNT(*) FROM trip_list WHERE trip_name='allowed'"),((1,),))
            self.assertFalse(self.sql("SELECT * FROM trip_country_review"))

    def test_review_only(self):
        with self.subTest(scenario="general"):
            self.assertEqual(self.client.get("/dashboard").status_code,200)
        before = self.sql("SELECT * FROM trip_list ORDER BY trip_id")
        with patch.dict(app.app.config,TRAVEL_018_REVIEW_ONLY=True):
            with self.subTest(scenario="blocked"), patch.object(db,"get_connection") as connect:
                self.assertEqual(self.client.get("/dashboard").status_code,503)
                self.assertEqual(self.client.post("/trips/add",data={"in_date":"9999-12-31"}).status_code,503)
                connect.assert_not_called()
                with self.client.get("/static/js/travel.js") as static:
                    self.assertEqual(static.status_code,200)
            with self.subTest(scenario="dates"):
                self.assertEqual(self.client.get("/dashboard/reviews").status_code,200)
                for extra in ({"in_date":" 9999-12-31 "},{"urls":'[{"visit_date":"9999-12-31"}]'}):
                    self.assertEqual(self.client.post("/dashboard/reviews",data=REVIEW|extra).status_code,422)
                    self.assertFalse(self.sql("SELECT * FROM trip_country_review"))
                for day in ("2024-02-30","2024-02-29"):
                    self.assertEqual(self.client.post("/dashboard/reviews",data=REVIEW|{"in_date":day}).status_code,303)
                    self.assertEqual(self.sql("SELECT state FROM trip_country_review"),(("confirmed_duplicate",),))
                print("REVIEW_ONLY extra invalid/valid 303 sentinel/urls 422 ordinary 503")
        self.assertEqual(self.sql("SELECT * FROM trip_list ORDER BY trip_id"),before)

    def test_restart_compatibility(self):
        self.ready()
        server = self.sql("SELECT @@server_uuid")[0][0]
        for key in ("normal","unreviewed","legacy"):
            with self.subTest(scenario=key):
                if key == "unreviewed":
                    self.sql("DELETE FROM trip_country_review")
                if key == "legacy":
                    self.sql("UPDATE country_list SET unlimited_visit_yn='Y',visit_count=NULL WHERE country_id=2")
                before = self.sql("SELECT * FROM country_list ORDER BY country_id")
                self.assertEqual(self.client.get("/dashboard").status_code,200)
                result = subprocess.run([sys.executable,"-B","-I",str(Path(__file__).resolve()),"--restart"],
                    input=json.dumps([pymysql.connect.disposable_port,self.f.schema,server,os.environ["DB_PASSWORD"]]),
                    text=True,capture_output=True,timeout=30)
                self.assertEqual(result.returncode,0,result.stderr[-300:])
                self.assertEqual(result.stdout.strip(),"200 1")
                self.assertEqual(before,self.sql("SELECT * FROM country_list ORDER BY country_id"))

    def test_ready(self):
        self.ready()
        with self.subTest(scenario="links"):
            self.access()
            self.assertEqual(self.client.get("/trips/1").status_code,200)
            self.assertEqual(self.client.post("/trips/1/urls", data={"urls":"[]","trip_urls_version":"old"}).status_code,503)
        with self.subTest(scenario="nullable"):
            self.sql("UPDATE trip_location_list SET trip_country_id=NULL")
            db._verified.clear()
            self.access()
            self.assertEqual(self.sql("SELECT trip_country_id FROM trip_location_list"),((None,),))
        with self.subTest(scenario="final_status"):
            self.sql("ALTER TABLE location_list MODIFY visit_status ENUM('TRIP','WORK','LIFE','PICK') NULL")
            db._verified.clear()
            self.access()

    def test_failure_classes(self):
        with self.subTest(scenario="offline"), patch.object(pymysql,"connect",side_effect=pymysql.OperationalError(2003,"offline")):
            with self.assertRaises(pymysql.OperationalError):
                db.get_connection()
        for key,code,exception in [("denied",1142,db.DatabaseCompatibilityError),("disconnect",2013,pymysql.OperationalError)]:
            with self.subTest(scenario=key), patch.object(db,"_check_schema",side_effect=pymysql.OperationalError(code,"probe")):
                with self.assertRaises(exception):
                    db.get_connection()
                self.assertFalse(db._verified)
        with self.subTest(scenario="recovered"):
            self.access()

    def test_cache_scope(self):
        other = self.fixture()
        with patch.object(db,"_check_schema",wraps=db._check_schema) as check:
            with self.subTest(scenario="concurrent"):
                with ThreadPoolExecutor(2) as pool:
                    list(pool.map(lambda _:self.access(), range(2)))
                self.assertEqual(check.call_count,1)
            with self.subTest(scenario="other_schema"), patch.object(db,"DB_NAME",other.schema):
                with self.assertRaises(db.DatabaseCompatibilityError):
                    db.get_connection()
                other.prepare_review_fixture()
                with db.get_connection():
                    pass
                self.assertEqual(check.call_count,3)
            with self.subTest(scenario="return"):
                self.access()
                self.assertEqual(check.call_count,3)
            original = pymysql.cursors.Cursor.fetchone
            for key,index in (("server",0),("account",2),("target",1),("port",3)):
                def identity(cur):
                    row = original(cur)
                    if row and len(row)==4 and row[1]==self.f.schema:
                        replacement = row[3] + 1 if key == "port" else "different"
                        return row[:index]+(replacement,)+row[index+1:]
                    return row
                with self.subTest(scenario=key), patch.object(pymysql.cursors.Cursor,"fetchone",identity):
                    count = check.call_count
                    if key in ("target", "port"):
                        before = db._verified.copy()
                        with self.assertRaisesRegex(db.DatabaseCompatibilityError,"target"):
                            with db.get_connection():
                                pass
                        self.assertEqual(check.call_count, count)
                        self.assertEqual(db._verified, before)
                    else:
                        self.access()
                        self.assertEqual(check.call_count,count+1)

    def test_transaction_boundary(self):
        import tempfile
        with self.subTest(scenario="cli"), tempfile.TemporaryDirectory() as tmp:
            # Prepare requires a real nonempty backup of this disposable fixture.
            self.sql("UPDATE trip_list SET out_date='9999-12-31' WHERE trip_id=1")
            dump = Path(tmp)/"fixture.sql"
            exe = Path(os.environ["TRAVEL_TEST_MYSQL_BIN"])/"mysqldump.exe"
            subprocess.run([str(exe),"--no-defaults","--host=127.0.0.1","--port="+str(pymysql.connect.disposable_port),
                "--user=root","--result-file="+str(dump),self.f.schema],
                env=dict(os.environ,MYSQL_PWD=os.environ["DB_PASSWORD"]),timeout=30,check=True)
            for args in (["--offline-confirmed","--backup",str(dump),"prepare","--life-id","1"],["gate"]):
                with patch.object(db,"_check_schema",side_effect=AssertionError), patch.object(sys,"argv",
                        ["migrate","--database",self.f.schema]+args):
                    result = migrate_018.main()
                    self.assertEqual(result,0 if migrate_018.gate(self.f.conn)["cutover_allowed"] else 2)
        with self.subTest(scenario="isolation"):
            with db.get_connection() as con, con.cursor() as c:
                from repositories import locks
                locks.begin_018_write(c)
                c.execute("SELECT trip_name FROM trip_list WHERE trip_id=1 FOR UPDATE")
                name=c.fetchone()[0]
                c.execute("UPDATE trip_list SET trip_name='rollback' WHERE trip_id=1")
                con.rollback()
            self.assertEqual(self.sql("SELECT trip_name FROM trip_list WHERE trip_id=1"),((name,),))
