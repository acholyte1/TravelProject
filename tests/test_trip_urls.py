"""019 regression coverage. Only use the disposable MySQL test environment."""
import json
import os
import re
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, Event
from unittest.mock import patch

import pymysql
from werkzeug.datastructures import MultiDict

import test_018_expand_mysql as expanded
import test_visit_mysql as mysql
from app import app
from trip_urls import load_trip_urls, parse_trip_urls

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
URL = "https://example.org/docs?a=1&share=ABC#sheet"
LINK = {"url": URL}


def expand_url_fixture(conn):
    """Run the 018 conversion on the disposable 016+019 fixture for active-mode runs."""
    from scripts.migrate_018_data import migrate_data, backfill_city_parents, create_views
    from scripts.migrate_018_expand import apply_expand, create_review_tables

    with conn.cursor() as cur:
        apply_expand(cur)
    migrate_data(conn, life_trip_ids=[])
    backfill_city_parents(conn)
    with conn.cursor() as cur:
        create_review_tables(cur)
        create_views(cur)


def version(trip=1):
    page = app.test_client().get(f"/trips/{trip}")
    return re.search(r'data-links-version="(\w+)"', page.text)[1]


def save(rows, token, trip=1):
    return app.test_client().post(f"/trips/{trip}/urls", data={
        "trip_urls_version": token, "urls": json.dumps(rows)}).status_code


class LinkValidation(unittest.TestCase):
    def test_boundaries_and_defaults(self):
        longest = URL.ljust(2048, "x")
        for platform in ("other", "blog", "instagram", "youtube", "map"):
            row = dict(url=" "+longest+" ", title="한"*150, platform=platform)
            actual = parse_trip_urls(json.dumps([row]), [])[0]
            self.assertEqual(actual, dict(row, url=longest))
        for title in (None, "  ", ""):
            self.assertEqual(parse_trip_urls(json.dumps([dict(LINK, title=title)]), []),
                             [dict(LINK, title=None, platform="other")])

    def test_invalid_rows(self):
        for row in [None, [], {}, dict(LINK, id=True), dict(LINK, title="x"*151),
                    dict(LINK, platform="docs"), dict(LINK, title="a\0"), dict(LINK, title="\ud800"),
                    *[dict(url=url) for url in ("", URL.ljust(2049, "x"), "javascript:alert(1)",
                      "file:///tmp", "data:text/html,hi", "https://a@b", "http://-a.org",
                      "https://example.org:0", "https://a b")]]:
            with self.subTest(row=row), self.assertRaises(ValueError):
                parse_trip_urls(json.dumps([row]), [{"id": 1}])


@unittest.skipUnless(os.getenv("TRAVEL_TEST_MYSQL") == "1", "requires disposable MySQL")
class TripURLs(unittest.TestCase):
    def setUp(self):
        self.f = mysql.VisitMySQLTest()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp(expand=False)
        self.db = self.f.connect(self.f.schema, autocommit=True)
        self.addCleanup(self.db.close)
        if app.config["TRAVEL_018_ENABLED"]:
            expand_url_fixture(self.db)

    def sql(self, statement):
        with self.db.cursor() as cur:
            cur.execute(statement)
            return cur.fetchall()

    def rows(self):
        return self.sql("SELECT trip_url_id,title,url,platform,sort_order,created_at,updated_at "
                        "FROM trip_url WHERE trip_id=1 ORDER BY sort_order,trip_url_id")

    def test_migration_and_missing_schema(self):
        self.f.seed_order()
        self.sql("INSERT INTO trip_location_url(trip_location_id,url) VALUES(1,'https://example.org')")
        before = self.sql("SELECT * FROM trip_location_url")
        self.sql((MIGRATIONS / "rollback/019_trip_url.sql").read_text())
        page = app.test_client().get("/trips/1")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("data-links-version", page.text)
        self.assertEqual(save([], "old"), 503)
        self.sql((MIGRATIONS / "019_trip_url.sql").read_text())
        self.assertEqual(before, self.sql("SELECT * FROM trip_location_url"))
        # Trip 1 has visits with restrictive foreign keys. Isolate the new FK on trip 2.
        self.assertEqual(save([LINK], version(2), 2), 200)
        self.sql("UPDATE trip_list SET trip_id=20 WHERE trip_id=2")
        self.assertEqual(self.sql("SELECT trip_id FROM trip_url"), ((20,),))
        self.sql("DELETE FROM trip_list WHERE trip_id=20")
        self.assertFalse(self.sql("SELECT * FROM trip_url"))

    def test_schema_matches_016(self):
        def columns(table):
            return self.sql("SELECT column_type,is_nullable,column_default,extra,collation_name "
                            "FROM information_schema.columns WHERE table_schema=DATABASE() AND "
                            f"table_name='{table}' AND column_name!='visit_date' ORDER BY ordinal_position")
        self.assertEqual(columns("trip_url"), columns("trip_location_url"))
        self.assertEqual(columns("trip_url")[1][0], columns("trip_list")[0][0])
        self.assertEqual(self.sql("SELECT column_name FROM information_schema.key_column_usage "
                                  "WHERE table_schema=DATABASE() AND table_name='trip_url' "
                                  "AND constraint_name='PRIMARY'"), (("trip_url_id",),))
        self.assertEqual(self.sql("SELECT column_name,referenced_table_name,referenced_column_name "
                                  "FROM information_schema.key_column_usage WHERE table_schema=DATABASE() "
                                  "AND table_name='trip_url' AND referenced_table_name IS NOT NULL"),
                         (("trip_id", "trip_list", "trip_id"),))
        self.assertEqual(self.sql("SELECT column_name FROM information_schema.statistics WHERE "
                                  "table_schema=DATABASE() AND table_name='trip_url' AND "
                                  "index_name='idx_trip_url_order' ORDER BY seq_in_index"),
                         (("trip_id",), ("sort_order",), ("trip_url_id",)))
        self.assertEqual(self.sql("SELECT engine,table_collation FROM information_schema.tables "
                                  "WHERE table_schema=DATABASE() AND table_name='trip_url'"),
                         (("InnoDB", "utf8mb4_0900_ai_ci"),))

    def test_diff_and_counts(self):
        from dashboard_018 import load_dashboard
        self.f.seed_order()

        def counts():
            with self.db.cursor(pymysql.cursors.DictCursor) as cur:
                dashboard = load_dashboard(cur)
            return dashboard, [self.sql(f"SELECT * FROM {table} ORDER BY 1") for table in (
                "country_visit_count_view", "location_visit_count_view", "trip_location_list",
                "trip_country_list", "trip_location_score", "trip_list")]

        before = counts()
        self.assertEqual(save([LINK, LINK, LINK], version()), 200)
        a, b, c = self.rows()
        self.assertEqual(a[1:5], (None, URL, "other", 0))
        ordered = [dict(LINK, id=row[0], sort_order=500) for row in (c, b, a)]
        self.assertEqual(save(ordered, version()), 200)
        self.assertEqual([row[0] for row in self.rows()], [c[0], b[0], a[0]])
        self.assertEqual([row[4] for row in self.rows()], [0, 1, 2])
        changed = [dict(ordered[2], title="  일정 ", url="http://example.org", platform="map"),
                   ordered[1], LINK]
        self.assertEqual(save(changed, version()), 200)
        first, second, third = self.rows()
        self.assertEqual(first[:6], (a[0], "일정", "http://example.org", "map", 0, a[5]))
        self.assertEqual(second, b)
        self.assertGreater(third[0], c[0])
        self.assertEqual(third[4], 2)
        changed[2] = dict(LINK, id=third[0])
        token = version()
        self.assertEqual(save(changed, token), 200)
        self.assertEqual(self.rows(), (first, second, third))
        self.assertEqual(version(), token)
        self.assertEqual(save(changed[:2], token), 200)
        self.assertEqual(self.rows(), (first, second))
        self.assertEqual(before, counts())
        self.assertEqual(save([], version()), 200)
        self.assertFalse(self.rows())

    def test_reject_malformed_and_foreign_ids(self):
        self.assertEqual(save([LINK], version()), 200)
        self.assertEqual(save([LINK], version(2), 2), 200)
        before = self.sql("SELECT * FROM trip_url")
        token = version()
        fields = [("trip_urls_version", token), ("urls", "[]")]
        for payload in (fields[:1], fields[1:], fields+fields[:1], fields+fields[1:],
                        *[[fields[0], ("urls", raw)] for raw in ("null", "{", "{}", "", "[null]")]):
            response = app.test_client().post("/trips/1/urls", data=MultiDict(payload))
            self.assertEqual(response.status_code, 422)
        for ids in ((2,), (999,), (1, 1)):
            self.assertEqual(save([dict(LINK, id=i) for i in ids], token), 422)
        with patch.dict(app.config, MAX_CONTENT_LENGTH=128):
            self.assertEqual(save([LINK]*100, token), 413)
        self.assertEqual(before, self.sql("SELECT * FROM trip_url"))

    def test_multipart_urls_field_limit(self):
        # Match the browser's FormData transport. ASCII padding counts one byte
        # per space and leaves the JSON (and therefore the stored row) unchanged.
        self.assertEqual(save([LINK], version()), 200)
        before = self.rows()
        token = version()
        payload = json.dumps([dict(LINK, id=before[0][0])])
        limit = app.config["MAX_FORM_MEMORY_SIZE"]
        self.assertEqual(limit, 500_000)
        for size, status in ((limit, 200), (limit + 1, 413)):
            with self.subTest(size=size):
                response = app.test_client().post("/trips/1/urls", content_type="multipart/form-data",
                    data={"trip_urls_version": token, "urls": payload.ljust(size)})
                self.assertEqual(response.status_code, status)
                self.assertEqual(self.rows(), before)
                self.assertEqual(version(), token)

    def test_prior_snapshot_and_stale_edits(self):
        token = version()
        old = self.f.connect(self.f.schema)
        with old.cursor() as cur:
            cur.execute("SELECT * FROM trip_url")
        self.assertEqual(save([LINK, LINK], token), 200)
        self.f.request_context.observer = old
        self.assertEqual(save([], token), 409)
        token = version()
        self.sql("UPDATE trip_list SET trip_name='renamed' WHERE trip_id=1")
        self.assertEqual(save([dict(LINK, id=2), dict(LINK, id=1)], token), 200)
        reordered = self.rows()
        self.assertEqual(save([dict(LINK, id=1)], token), 409)
        self.assertEqual(self.rows(), reordered)
        token = version()
        self.assertEqual(save([dict(LINK, id=2, title="winner")], token), 200)
        self.assertEqual(save([dict(LINK, id=2, title="stale")], token), 409)
        self.assertEqual(self.rows()[0][1], "winner")
        token = version()
        self.assertEqual(save([], token), 200)
        self.assertEqual(save([dict(LINK, id=2, title="stale")], token), 409)
        self.assertFalse(self.rows())

    def test_parallel_saves(self):
        token = version()
        barrier = Barrier(2)

        def race(title):
            barrier.wait(5)
            return save([dict(LINK, title=title)], token)
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(race, ("A", "B"))), [200, 409])
        self.assertEqual(len(self.rows()), 1)
        for _ in range(3):
            token, other = version(), version(2)
            with ThreadPoolExecutor(2) as pool:
                one = pool.submit(save, [LINK], token)
                two = pool.submit(save, [LINK], other, 2)
                self.assertEqual((one.result(), two.result()), (200, 200))

    def test_empty_lists_read_before_parallel_inserts(self):
        # Empty collections share an InnoDB index gap. Both transactions must
        # finish reading it before either can insert into it.
        tokens = {trip: version(trip) for trip in (1, 2)}
        synchronized = Event()
        read_both = Barrier(2, action=synchronized.set, timeout=10)

        def read_then_wait(cursor, trip_id):
            result = load_trip_urls(cursor, trip_id)
            self.assertEqual(result[0], [])
            read_both.wait()
            return result

        def write(trip):
            return save([dict(title=f"Trip {trip}", url=f"{URL}/{trip}")], tokens[trip], trip)

        with patch("app.load_trip_urls", read_then_wait), ThreadPoolExecutor(2) as pool:
            statuses = list(pool.map(write, (1, 2)))
        self.assertTrue(synchronized.is_set())
        self.assertEqual(statuses, [200, 200])
        self.assertEqual(self.sql("SELECT trip_id,title,url,sort_order FROM trip_url ORDER BY trip_id"),
                         ((1, "Trip 1", URL+"/1", 0), (2, "Trip 2", URL+"/2", 0)))

    def test_parallel_city_and_trip_links(self):
        self.f.seed_country_visits()
        self.f.seed_visit("city", 1, None, None)
        page = app.test_client().get("/trips/1")
        city_token = re.search(r'data-version="(\w+)" data-memo', page.text)[1]
        token = version()
        barrier = Barrier(2)

        def city():
            barrier.wait(5)
            return app.test_client().post("/trips/1/countries/1/locations", headers={"X-Trip-Detail": "1"},
                data=dict(action="edit", location_id=1, trip_location_id=1, location_in="2026-01-02",
                          visit_version=city_token, urls=json.dumps([dict(LINK, title="City")]))).status_code

        with ThreadPoolExecutor(1) as pool:
            pending = pool.submit(city)
            barrier.wait(5)
            self.assertEqual(save([dict(LINK, title="Trip")], token), 200)
            self.assertEqual(pending.result(), 200)
        self.assertEqual(self.rows()[0][1], "Trip")
        self.assertEqual(self.sql("SELECT title FROM trip_location_url"), (("City",),))

    def test_rollback_after_partial_write(self):
        self.assertEqual(save([LINK], version()), 200)
        before = self.rows()
        token = version()
        for code in (1205, 1213):
            def fail(sql):
                if sql.startswith("INSERT INTO trip_url"):
                    raise pymysql.OperationalError(code, "injected")
            conn = self.f.connect(self.f.schema)
            self.f.watch_sql(conn, before=fail)
            self.f.request_context.observer = conn
            self.assertEqual(save([dict(LINK, id=1, title="changed"), LINK], token), 409)
            self.assertEqual(self.rows(), before)

    def test_delete_wins_against_waiting_writer(self):
        self.assertEqual(save([LINK], version()), 200)
        token = version()
        before = self.rows()
        waiting = Event()
        self.sql("START TRANSACTION")
        self.sql("UPDATE trip_list SET is_deleted=1 WHERE trip_id=1")

        def write():
            conn = self.f.connect(self.f.schema)
            self.f.watch_sql(conn, before=lambda sql: waiting.set())
            self.f.request_context.observer = conn
            return save([], token)
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(write)
            try:
                self.assertTrue(waiting.wait(5))
            finally:
                self.db.commit()
            self.assertEqual(result.result(5), 404)
        self.assertEqual(app.test_client().get("/trips/1").status_code, 404)
        self.assertEqual(self.rows(), before)

    def test_writer_wins_against_delete(self):
        token = version()
        locked, release = Event(), Event()

        def write():
            def pause(sql):
                if "FROM trip_list" in sql:
                    locked.set()
                    self.assertTrue(release.wait(5))
            conn = self.f.connect(self.f.schema)
            self.f.watch_sql(conn, after=pause)
            self.f.request_context.observer = conn
            return save([LINK], token)
        with ThreadPoolExecutor(2) as pool:
            writer = pool.submit(write)
            self.assertTrue(locked.wait(5))
            delete = pool.submit(app.test_client().post, "/trips/1/delete")
            release.set()
            self.assertEqual(writer.result(), 200)
            self.assertEqual(delete.result().status_code, 302)
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(save([], token), 404)


@unittest.skipUnless(os.getenv("TRAVEL_TEST_MYSQL") == "1", "requires disposable MySQL")
class ExpandedURLs(unittest.TestCase):
    def test_deep_json_rejected_without_writes(self):
        fixture = expanded.Test018ExpandMySQL()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        # Also cover 019 installed before the 018 conversion, with existing data.
        with fixture.conn.cursor() as cur:
            cur.execute((MIGRATIONS / "019_trip_url.sql").read_text())
            cur.execute("INSERT INTO trip_url(trip_id,url) VALUES(1,%s)", (URL,))
            cur.execute("SELECT * FROM trip_url")
            before = cur.fetchall()
        fixture.prepare_review_fixture()
        with fixture.conn.cursor() as cur, patch("app.get_connection", fixture.route_connection), \
                patch.dict(app.config, TRAVEL_018_ENABLED=True):
            token = version()
            cur.execute("SELECT * FROM trip_url")
            self.assertEqual(cur.fetchall(), before)
            def check_rejection(raw):
                response = app.test_client().post("/trips/1/urls", content_type="multipart/form-data",
                    data={"trip_urls_version": token, "urls": raw})
                self.assertEqual(response.status_code, 422)
                self.assertTrue(response.json["error"])
                cur.execute("SELECT * FROM trip_url")
                self.assertEqual(cur.fetchall(), before)
                self.assertEqual(version(), token)

            # Patch only app.py's binding, leaving Flask and trip_urls.json intact.
            # [] would be a valid full delete if it reached the normal parser.
            with self.subTest(case="injected"), patch("app.json", wraps=json) as parser:
                parser.loads.side_effect = RecursionError("nested array")
                check_rejection("[]")
                parser.loads.assert_called_once_with("[]")
            for depth in (5_000, 100_000):
                with self.subTest(depth=depth):
                    check_rejection("[" * depth + "]" * depth)

    def test_all_types_and_review_mode(self):
        self.check_link_types(review=False)

    def test_review_only_links(self):
        self.check_link_types(review=True)

    def check_link_types(self, *, review):
        from dashboard_018 import load_dashboard, build_dashboard

        fixture = expanded.Test018ExpandMySQL()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.prepare_review_fixture()
        with fixture.conn.cursor() as cur, patch("app.get_connection", fixture.route_connection):
            cur.execute((MIGRATIONS / "019_trip_url.sql").read_text())
            cur.execute("INSERT INTO trip_list(trip_name,trip_type) VALUES('Trip','TRIP'),('Pick','PICK')")
            cur.execute("INSERT INTO trip_country_review(life_visit_id,ordinary_visit_id,life_trip_id,"
                        "ordinary_trip_id,country_id,state) VALUES(1,2,1,2,1,'confirmed_duplicate')")
            with patch.dict(app.config, TRAVEL_018_ENABLED=True):
                with fixture.conn.cursor(pymysql.cursors.DictCursor) as reader:
                    baseline = load_dashboard(reader)
                self.assertEqual(baseline["country_reviews"][0]["state"], "confirmed_duplicate")
                for table in ("trip_country_purpose_view", "trip_location_purpose_view"):
                    cur.execute(f"SELECT * FROM {table} ORDER BY 1")
                    before = cur.fetchall()
                    for trip, kind in enumerate(("LIFE", "WORK", "TRIP", "PICK"), 1):
                        with self.subTest(view=table, purpose=kind):
                            cur.execute("SELECT trip_type FROM trip_list WHERE trip_id=%s", (trip,))
                            self.assertEqual(cur.fetchone()[0], kind)
                            self.assertEqual(save([LINK, LINK], version(trip), trip), 200)
                    cur.execute(f"SELECT * FROM {table} ORDER BY 1")
                    self.assertEqual(before, cur.fetchall())
                with fixture.conn.cursor(pymysql.cursors.DictCursor) as reader:
                    after = load_dashboard(reader)
                self.assertEqual(after["country_reviews"], baseline["country_reviews"])
                self.assertEqual(build_dashboard(after, {}), build_dashboard(baseline, {}))
                token = version()
            if review:
                with patch.dict(app.config, TRAVEL_018_ENABLED=False, TRAVEL_018_REVIEW_ONLY=True):
                    self.assertEqual(save([], token), 503)
                    self.assertEqual(app.test_client().get("/trips/1").status_code, 503)
            cur.execute("SELECT COUNT(*) FROM trip_url")
            self.assertEqual(cur.fetchone()[0], 8)
