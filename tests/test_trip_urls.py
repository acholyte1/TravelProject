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
from trip_urls import parse_trip_urls

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
URL = "https://example.org/docs?a=1&share=ABC#sheet"
LINK = {"url": URL}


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
        self.f.setUp()
        self.db = self.f.connect(self.f.schema, autocommit=True)
        self.addCleanup(self.db.close)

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
        self.assertEqual(self.sql("SELECT column_name FROM information_schema.statistics WHERE "
                                  "table_schema=DATABASE() AND table_name='trip_url' AND "
                                  "index_name='idx_trip_url_order' ORDER BY seq_in_index"),
                         (("trip_id",), ("sort_order",), ("trip_url_id",)))
        self.assertEqual(self.sql("SELECT engine,table_collation FROM information_schema.tables "
                                  "WHERE table_schema=DATABASE() AND table_name='trip_url'"),
                         (("InnoDB", "utf8mb4_0900_ai_ci"),))

    def test_diff_and_counts(self):
        from dashboard import load_dashboard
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
        changed = [dict(ordered[2], title="  일정 ", url="http://example.org", platform="map"),
                   ordered[1], LINK]
        self.assertEqual(save(changed, version()), 200)
        first, second, third = self.rows()
        self.assertEqual(first[:6], (a[0], "일정", "http://example.org", "map", 0, a[5]))
        self.assertEqual(second, b)
        self.assertGreater(third[0], c[0])
        self.assertEqual(third[4], 2)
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
        self.assertEqual(save([dict(LINK, id=1)], token), 409)
        token = version()
        self.assertEqual(save([], token), 200)
        self.assertEqual(save([dict(LINK, id=1, title="stale")], token), 409)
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
    def test_all_types_and_review_mode(self):
        fixture = expanded.Test018ExpandMySQL()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.prepare_review_fixture()
        with fixture.conn.cursor() as cur, patch("app.get_connection", fixture.route_connection):
            cur.execute((MIGRATIONS / "019_trip_url.sql").read_text())
            cur.execute("INSERT INTO trip_list(trip_name,trip_type) VALUES('Trip','TRIP'),('Pick','PICK')")
            with patch.dict(app.config, TRAVEL_018_ENABLED=True):
                for table in ("trip_country_purpose_view", "trip_location_purpose_view"):
                    cur.execute(f"SELECT * FROM {table} ORDER BY 1")
                    before = cur.fetchall()
                    for trip in range(1, 5):
                        self.assertEqual(save([LINK, LINK], version(trip), trip), 200)
                    cur.execute(f"SELECT * FROM {table} ORDER BY 1")
                    self.assertEqual(before, cur.fetchall())
                token = version()
            with patch.dict(app.config, TRAVEL_018_ENABLED=False, TRAVEL_018_REVIEW_ONLY=True):
                self.assertEqual(save([], token), 503)
                self.assertEqual(app.test_client().get("/trips/1").status_code, 503)
            cur.execute("SELECT COUNT(*) FROM trip_url")
            self.assertEqual(cur.fetchone()[0], 8)
