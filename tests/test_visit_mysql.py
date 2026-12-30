"""Opt-in HTTP integration tests against a disposable MySQL schema."""

import json
import os
import re
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from threading import Barrier, Event, local
from unittest.mock import patch
from uuid import uuid4

import pymysql

import config
from coverage_metrics import MetricCoverage
from coverage_races import RaceCoverage
from coverage_locks import background, control, observe
from app import VISIT_LOCK_RETRY_MESSAGE, app


@unittest.skipUnless(os.getenv("TRAVEL_TEST_MYSQL") == "1", "opt-in MySQL integration tests")
class VisitMySQLTest(MetricCoverage, RaceCoverage, unittest.TestCase):
    @classmethod
    def connect(cls, database=None, **kwargs):
        return pymysql.connect(
            host=config.DB_HOST, user=config.DB_USER, password=config.DB_PASSWORD,
            database=database, connect_timeout=5, read_timeout=15, **kwargs,
        )

    @classmethod
    def setUpClass(cls):
        with cls.connect() as conn, conn.cursor() as cursor:
            cursor.execute("SELECT VERSION(), @@transaction_isolation")
            version, isolation = cursor.fetchone()
            print(f"MySQL {version}, transaction isolation: {isolation}")

    def drop_schema(self, schema):
        with self.connect(autocommit=True) as conn, conn.cursor() as cursor:
            cursor.execute(f"DROP DATABASE `{schema}`")

    def setUp(self, *, expand=True):
        # DDL commits implicitly. Discard the entire test schema even on setup or assertion failure.
        self.schema = f"travel_visit_test_{uuid4().hex}"
        with self.connect(autocommit=True) as conn, conn.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE `{self.schema}`")
        self.addCleanup(self.drop_schema, self.schema)
        migrations = Path(__file__).resolve().parents[1] / "migrations"
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cursor:
            for filename in (
                "baseline_009.sql", "010_add_country_name_unique.sql",
                "011_add_trip_is_deleted_constraints.sql", "012_calendar_visibility.sql",
                "013_visit_count_views.sql", "014_visit_scores.sql", "015_city_order.sql", "016_visit_details.sql", "019_trip_url.sql",
            ):
                sql = (migrations / filename).read_text(encoding="utf-8")
                sql = "\n".join(line for line in sql.splitlines() if not line.startswith("--"))
                for statement in sql.split(";"):
                    if statement.strip():
                        cursor.execute(statement)
            cursor.execute("INSERT INTO country_list (country_id, country_name) VALUES (1, 'Test country')")
            cursor.execute("INSERT INTO location_list (location_id, country_id, location_name) VALUES (1, 1, 'Test city')")
            cursor.execute("INSERT INTO trip_list (trip_id, trip_name) VALUES (1, 'First trip'), (2, 'Second trip')")

            # Keep migration tests on their original DDL until their API phase.
            if expand and self._testMethodName not in {
                "test_visit_details_migration", "test_calendar_migration_and_rollback",
                "test_personal_calendar_transfer", "test_score_migration_rollback",
                "test_score_partial_ddl_recovery",
            }:
                from test_trip_urls import expand_url_fixture
                expand_url_fixture(conn)

        self.request_context = local()
        patcher = patch("app.get_connection", side_effect=self.route_connection)
        patcher.start()
        self.addCleanup(patcher.stop)
        previous_testing = app.config["TESTING"]
        app.config["TESTING"] = True
        self.addCleanup(app.config.__setitem__, "TESTING", previous_testing)

    def route_connection(self):
        observer = getattr(self.request_context, "observer", None)
        if observer is None:
            return self.connect(self.schema)
        self.request_context.observer = None
        return observer

    def test_dashboard_open_ended_year_options(self):
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cursor:
            cursor.execute("UPDATE trip_list SET trip_type='LIFE', in_date='1988-01-01', out_date='9999-12-31', "
                           "calendar_visible_yn='N' WHERE trip_id=2")
            cursor.execute("INSERT INTO trip_country_list(trip_id,country_id,in_date,out_date) "
                           "VALUES (2,1,'2017-02-01','2017-02-03')")
        client = app.test_client()
        visible = client.get("/dashboard?calendar_only=0&year=2017")
        self.assertEqual(visible.status_code, 200)
        self.assertIn('value="2017" selected', visible.text)
        self.assertNotIn('value="9999"', visible.text)
        self.assertIn("무기한 기록", visible.text)
        default = client.get("/dashboard?year=2017")
        self.assertEqual(default.status_code, 200)
        self.assertNotIn('value="2017"', default.text)
        self.assertIn('data-year=""', default.text)

    def test_dashboard_read_only_018_schema(self):
        from dashboard_018 import load_dashboard
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cursor:
            cursor.execute("UPDATE country_list SET visit_status='TRIP' WHERE country_id=1")
            cursor.execute("UPDATE location_list SET visit_status='TRIP' WHERE location_id=1")
            cursor.execute("UPDATE trip_list SET in_date='2023-12-30', out_date='2024-01-03' WHERE trip_id=1")
            cursor.execute("UPDATE trip_list SET in_date='2024-05-01', out_date='2024-05-02', is_deleted=1 WHERE trip_id=2")
            cursor.execute("INSERT INTO trip_list(trip_id,trip_name,in_date,out_date,calendar_visible_yn) "
                           "VALUES (3,'Hidden trip','2020-01-01','2020-01-10','N')")
            cursor.execute("INSERT INTO trip_country_list(trip_country_id,trip_id,country_id,in_date,out_date) VALUES "
                           "(1,1,1,'2023-12-30','2024-01-03'),(2,1,1,'2024-01-01','2024-01-02'),"
                           "(3,2,1,'2024-05-01','2024-05-02')")
            cursor.execute("INSERT INTO trip_country_score(trip_country_id,country_score) VALUES (1,8),(2,9),(3,1)")
            cursor.execute("INSERT INTO trip_location_list(trip_location_id,trip_id,country_id,location_id,"
                           "location_in,location_out,memo) VALUES (1,1,1,1,'2023-12-30','2024-01-03','기록')")
            cursor.execute("INSERT INTO trip_location_score(trip_location_id,location_score) VALUES (1,10)")
            cursor.execute("INSERT INTO trip_location_url(trip_location_id,url) VALUES "
                           "(1,'https://example.org/1'),(1,'https://example.org/2')")
        with self.connect(self.schema) as conn, conn.cursor(pymysql.cursors.DictCursor) as cursor:
            before = load_dashboard(cursor)
        from dashboard_018 import build_dashboard
        stats = build_dashboard(before, {"year": 2024})
        self.assertEqual(stats["trip_count"],1)
        self.assertEqual(stats["total_days"],2)
        self.assertEqual(stats["rankings"]["country"]["finite"][0]["count"],1)
        self.assertEqual(str(stats["ratings"]["country"]["average"]),"8.5")
        self.assertEqual(stats["completeness"][1]["count"],1)
        response = app.test_client().get("/dashboard?year=2024")
        self.assertEqual(response.status_code,200)
        self.assertIn("8.5",response.text)
        options=app.test_client().get("/api/travel/options?scope=dashboard").json
        self.assertEqual(next(t["name"] for t in options["trip"] if t["id"]==3),"Hidden trip (만년달력 숨김)")
        self.assertNotIn(2,{t["id"] for t in options["trip"]})
        calendar=app.test_client().get("/api/travel/options?scope=calendar").json
        self.assertNotIn(3,{t["id"] for t in calendar["trip"]})
        with self.connect(self.schema) as conn, conn.cursor(pymysql.cursors.DictCursor) as cursor:
            self.assertEqual(before, load_dashboard(cursor))

    def test_visit_details(self):
        self.seed_order()
        client = app.test_client()
        path = "/trips/1/countries/1/locations"
        headers = {"X-Trip-Detail": "1"}

        def version():
            return re.search(r'data-key="1" data-value="1" data-score="8"\s+data-version="(\w+)"',
                             client.get("/trips/1").text)[1]

        def save(**fields):
            data = dict(action="edit", trip_location_id=1, location_id=1, location_in="2026-01-01")
            return client.post(path, data=data | fields, headers=headers)

        def delete(token):
            return client.post("/trips/1/visits/delete", headers=headers, data=dict(
                kind="location", visit_id=1, confirmed_score=8, visit_version=token))

        first = version()
        for value in ("\x00", "앞\x00뒤", "끝\x00"):
            with self.subTest(memo=value):
                rejected = save(visit_version=first, memo=value)
                self.assertEqual(rejected.status_code, 422)
                self.assertIn("U+0000", rejected.json["error"])
                self.assertEqual(version(), first)
        links = [{"url": "https://example.org", "title": "  후기  "},
                 {"url": "http://example.com/path", "platform": "blog"}]
        self.assertEqual(save(visit_version=first, memo="  a\\nb  ", urls=json.dumps(links)).status_code, 200)
        self.assertEqual(save(visit_version=first, memo="stale").status_code, 409)
        self.assertEqual(delete(first).status_code, 409)
        self.post_order([[3, 1], [4, 2]])
        self.assertEqual(save(location_in="2026-02-03", location_out="2026-02-05").status_code, 200)
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
            def rows():
                cur.execute("SELECT trip_location_url_id, title, created_at FROM trip_location_url "
                            "WHERE trip_location_id=1 ORDER BY sort_order, trip_location_url_id")
                return cur.fetchall()

            cur.execute("SELECT memo FROM trip_location_list WHERE trip_location_id=1")
            self.assertEqual(cur.fetchone(), ("a\\nb",))
            a, b = rows()
            self.assertEqual(a[1], "후기")
            self.assertIsNone(b[1])
            for item, old in zip(links, (a, b)):
                item["id"] = old[0]
            links[0]["title"] = "updated"
            token = version()
            self.assertEqual(save(visit_version=token, urls=json.dumps(links[::-1])).status_code, 200)
            self.assertEqual(rows(), (b, (a[0], "updated", a[2])))
            cur.execute("INSERT INTO trip_location_url(trip_location_id,url) VALUES (2,'https://example.net')")
            token = version()
            for bad in ([dict(links[0], id=cur.lastrowid)], links * 2, [{"url": "javascript:alert(1)"}],
                        [{"url": "https://-bad.org"}], [{"url": "https://example.org/" + "x"*2048}],
                        [dict(links[0], title="x"*151)], [dict(links[0], platform="bad")]):
                self.assertEqual(save(visit_version=token, urls=json.dumps(bad)).status_code, 422)
            prompt = save(visit_version=token, location_id=2)
            self.assertEqual(prompt.status_code, 409)
            self.assertIn("메모", prompt.json["message"])
            self.assertEqual(save(visit_version=token, memo="  ").status_code, 200)
            self.assertEqual(save(location_id=2, confirmed_change=prompt.json["confirm_change"]).status_code, 409)
            cur.execute("SELECT memo FROM trip_location_list WHERE trip_location_id=1")
            self.assertIsNone(cur.fetchone()[0])
            self.assertEqual(save(visit_version=version(), urls=json.dumps(links[1:])).status_code, 200)
            self.assertEqual(rows(), (b,))
            token = version()
            cur.execute("UPDATE trip_list SET is_deleted=1 WHERE trip_id=1")
            for response in (client.get("/trips/1"), client.get(path), save(), delete(token)):
                self.assertEqual(response.status_code, 404)
            self.assertEqual(rows(), (b,))
            cur.execute("UPDATE trip_list SET is_deleted=0 WHERE trip_id=1")
            self.assertEqual(delete(token).status_code, 200)
            self.assertFalse(rows())
            cur.execute("SELECT trip_location_id FROM trip_location_url")
            self.assertEqual(cur.fetchall(), ((2,),))

    def test_city_change_warnings_and_title_validation(self):
        self.seed_order()
        client = app.test_client()
        path = "/trips/1/countries/1/locations"

        def version():
            return re.search(r'data-key="1" data-value="1" data-score="\d*"\s+data-version="(\w+)"',
                             client.get("/trips/1").text)[1]

        def save(target=1, **fields):
            data = dict(action="edit", trip_location_id=1, location_id=target, visit_version=version(),
                        location_in="2026-01-01", location_out="2026-01-01")
            return client.post(path, headers={"X-Trip-Detail": "1"}, data=data | fields)

        def warning(expected, draft=False):
            result = save(2, discard_draft="1" if draft else "0")
            self.assertEqual(result.status_code, 409)
            for label in ("기존 평가(8점)", "메모", "외부 링크", "저장하지 않은 입력"):
                self.assertEqual(label in result.json["message"], label in expected, label)
            return result.json["confirm_change"]

        warning(["기존 평가(8점)"])
        with self.connect(self.schema, autocommit=True) as db, db.cursor() as cur:
            cur.execute("DELETE FROM trip_location_score WHERE trip_location_id=1")
        warning(["저장하지 않은 입력"], draft=True)
        self.assertEqual(save(memo="original").status_code, 200)
        warning(["메모"])
        item = dict(title="original", url="https://example.org", visit_date="2026-01-01")
        self.assertEqual(save(memo="", urls=json.dumps([item])).status_code, 200)
        token = warning(["외부 링크"])
        warning(["외부 링크", "저장하지 않은 입력"], draft=True)
        self.assertEqual(save(2, discard_draft="1", confirmed_change=token).status_code, 409)
        with self.connect(self.schema) as db, db.cursor() as cur:
            cur.execute("SELECT trip_location_url_id FROM trip_location_url WHERE trip_location_id=1")
            item["id"] = cur.fetchone()[0]
        before = version()
        for title in ("\x00", "a\x00b", "end\x00"):
            result = save(memo="lost", urls=json.dumps([dict(item, title=title)]))
            self.assertEqual(result.status_code, 422)
            self.assertIn("U+0000", result.json["error"])
            self.assertEqual(version(), before)
        self.assertEqual(save(2, discard_draft="1", confirmed_change=warning(
            ["외부 링크", "저장하지 않은 입력"], draft=True)).status_code, 200)

    def test_link_dates(self):
        self.seed_country_visits()
        self.seed_visit("city", 1, "2026-04-06", "2026-04-09")
        client = app.test_client()
        path = "/trips/1/countries/1/locations"
        start, end = "2026-04-06", "2026-04-09"

        def version():
            return re.search(r'data-version="(\w+)" data-memo', client.get("/trips/1").text)[1]

        def save(a=start, b=end, **changes):
            data = dict(action="edit", location_id=1, trip_location_id=1, location_in=a, location_out=b)
            return client.post(path, data=data | changes, headers={"X-Trip-Detail": "1"})

        def records():
            with self.connect(self.schema) as db, db.cursor() as cur:
                cur.execute("SELECT trip_location_url_id, title, url, platform, created_at, visit_date "
                            "FROM trip_location_url ORDER BY trip_location_url_id")
                return cur.fetchall()

        items = [dict(title=str(i), url=f"https://example.org/{i}", platform="map", visit_date=day)
                 for i, day in enumerate((end, start, None, start, "2026-04-07"))]
        token = version()
        for day in ("2026-04-05", "2026-04-10", "2026-02-30", "20260406", 1, []):
            with self.subTest(day=day):
                self.assertEqual(save(visit_version=token, urls=json.dumps([dict(items[0], visit_date=day)])).status_code, 422)
        for a, b in (("", end), (start, "")):
            self.assertEqual(save(a, b, visit_version=token, urls=json.dumps(items)).status_code, 422)
        self.assertEqual(save(visit_version=token, urls=json.dumps(items)).status_code, 200)
        before = records()
        token = version()
        for item, record in zip(items, before):
            item["id"] = record[0]
            del item["visit_date"]
        self.assertEqual(save(visit_version=token, urls=json.dumps(items)).status_code, 200)
        self.assertEqual(records(), before)
        with self.connect(self.schema, autocommit=True) as db, db.cursor() as cur:
            cur.execute("UPDATE trip_location_url SET visit_date='2026-04-08', updated_at=updated_at WHERE title='4'")
        self.assertEqual(save(visit_version=token, memo="stale").status_code, 409)
        old = records()
        failed = self.connect(self.schema)
        def fail(sql):
            if sql.startswith("UPDATE trip_location_url"):
                raise pymysql.OperationalError(1213, "rollback")
        self.watch_sql(failed, after=fail)
        self.request_context.observer = failed
        self.assertEqual(save(start, start).status_code, 422)
        self.assertEqual(records(), old)
        self.assertEqual(self.visit_period("city", 1), (date.fromisoformat(start), date.fromisoformat(end)))
        self.assertEqual(save(start, start).status_code, 200)
        self.assertEqual([r[-1] for r in records()], [None, date.fromisoformat(start), None, date.fromisoformat(start), None])
        self.assertEqual(save("", start).status_code, 200)
        self.assertTrue(all(r[-1] is None for r in records()))
        items[0]["visit_date"] = start
        self.assertEqual(save(start, start, visit_version=version(), urls=json.dumps(items)).status_code, 200)
        self.assertEqual(records()[0][-1], date.fromisoformat(start))
        self.assertEqual(save(start, "").status_code, 200)
        self.assertTrue(all(r[-1] is None for r in records()))
        self.assertEqual([r[:-1] for r in records()], [r[:-1] for r in before])

    def test_visit_details_race_and_rollback(self):
        self.seed_country_visits()
        self.seed_visit("city", 1, None, None)
        path = "/trips/1/countries/1/locations"
        headers = {"X-Trip-Detail": "1"}

        def snapshot():
            return re.search(r'data-memo="([^"]*)"', app.test_client().get("/trips/1").text)[1]

        token = re.search(r'data-version="(\w+)" data-memo', app.test_client().get("/trips/1").text)[1]
        def edit(value):
            return app.test_client().post(path, headers=headers, data=dict(
                action="edit", location_id=1, trip_location_id=1, visit_version=token, memo=value,
                location_in="2026-01-02", urls='[{"url":"https://example.org"}]')).status_code

        failed = self.connect(self.schema)
        def interrupt(sql):
            if sql.startswith("INSERT INTO trip_location_url"):
                raise pymysql.OperationalError(1213, "rollback")
        self.watch_sql(failed, before=interrupt)
        self.request_context.observer = failed
        self.assertEqual(edit("lost"), 422)
        self.assertEqual(snapshot(), "")
        barrier = Barrier(2)
        def race(value):
            barrier.wait(timeout=5)
            return edit(value)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(race, ["first", "second"]))
        self.assertEqual(sorted(results), [200, 409])
        self.assertEqual(snapshot(), ["first", "second"][results.index(200)])

    def test_visit_details_migration(self):
        self.seed_country_visits()
        self.seed_visit("city", 1, None, None)
        migrations = Path(__file__).resolve().parents[1] / "migrations"
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute("INSERT INTO trip_location_url(trip_location_id,url) VALUES (1,'https://example.org')")
            cur.execute("UPDATE trip_location_list SET trip_location_id=10")
            cur.execute("SELECT trip_location_id,platform,sort_order FROM trip_location_url")
            self.assertEqual(cur.fetchone(), (10, "other", 0))
            for folder in ("rollback", "."):
                for sql in (migrations / folder / "016_visit_details.sql").read_text(encoding="utf8").split(";"):
                    if sql.strip():
                        cur.execute(sql)
                cur.execute("SHOW TABLES LIKE 'trip_location_url'")
                self.assertEqual(bool(cur.fetchone()), folder == ".")
                cur.execute("SHOW COLUMNS FROM trip_location_list LIKE 'memo'")
                self.assertEqual(bool(cur.fetchone()), folder == ".")
            cur.execute("SHOW COLUMNS FROM trip_location_url LIKE 'visit_date'")
            self.assertEqual(cur.fetchone()[1:3], ("date", "YES"))
            cur.execute("SELECT trip_location_id,memo FROM trip_location_list")
            self.assertEqual(cur.fetchall(), ((10, None),))

    def test_travel_detail_filters(self):
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute("UPDATE country_list SET pick_yn='Y',visit_status=NULL")
            cur.execute("INSERT INTO country_list(country_id,country_name) VALUES (2,'Other')")
            cur.execute("INSERT INTO trip_country_list(trip_id,country_id) VALUES (1,1),(2,1),(2,2)")
            cur.execute("INSERT INTO trip_location_list(trip_id,country_id,location_id) VALUES (2,1,1)")
            cur.execute("UPDATE trip_list SET calendar_visible_yn='N' WHERE trip_id=1")

        client = app.test_client()

        def search(params):
            result = client.get("/api/travel/search?" + params)
            self.assertEqual(result.status_code, 200)
            return {(row["kind"], row["id"]): row for row in result.json["items"]}

        country = ("country", 1)
        city = ("location", 1)
        self.assertEqual(set(search("location_id=1")), {country, city})
        self.assertEqual(set(search("location_id=1&kind=location")), {city})
        self.assertFalse(search("location_id=1&country_id=2"))
        self.assertEqual(set(search("trip_id=1&status=TRIP")), {country})
        self.assertFalse(search("trip_id=1&status=PICK"))
        self.assertEqual(search("trip_id=1")[country], search("")[country])
        self.assertEqual(set(search("trip_id=1,2&country_id=1&country_id=2")), {country, city, ("country", 2)})
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute("UPDATE trip_list SET is_deleted=1 WHERE trip_id=2")
        self.assertFalse(search("trip_id=2"))
        options = client.get("/api/travel/options").json
        self.assertEqual([row["id"] for row in options["trip"]], [1])
        self.assertEqual(options["location_visits"], [])
        self.assertEqual(options["country_visits"], [{"trip_id": 1, "id": 1}])

    def test_calendar_detail_filters(self):
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute("INSERT INTO trip_list(trip_id,trip_name,is_deleted,calendar_visible_yn) "
                        "VALUES (3,'Deleted',1,'Y'),(4,'Hidden',0,'N')")
            cur.execute("UPDATE trip_list SET in_date='2024-06-01', out_date='2024-06-04'")
            cur.execute("UPDATE trip_list SET calendar_visible_yn='Y' WHERE trip_id IN (1,2)")
            cur.execute("INSERT INTO country_list(country_id,country_name) VALUES (2,'Other'),(3,'Private')")
            cur.execute("INSERT INTO location_list(location_id,country_id,location_name) "
                        "VALUES (2,2,'Other city'),(3,3,'Private city')")
            for trip, country, day in [(1,1,1),(1,2,2),(2,1,1),(3,3,1),(4,3,1)]:
                start = date(2024, 6, day)
                cur.execute("INSERT INTO trip_country_list(trip_id,country_id,in_date,out_date) "
                            "VALUES (%s,%s,%s,%s)", (trip, country, start, date(2024, 6, 3)))
                cur.execute("INSERT INTO trip_location_list(trip_id,country_id,location_id,location_in,location_out) "
                            "VALUES (%s,%s,%s,%s,%s)", (trip, country, country, start, start))

        client = app.test_client()
        options = client.get("/api/travel/options?scope=calendar").json
        for key in ("trip", "country", "location"):
            self.assertEqual({r["id"] for r in options[key]}, {1, 2})
        for key in ("country_visits", "location_visits"):
            self.assertEqual({r["trip_id"] for r in options[key]}, {1, 2})

        def verify(day, query, count):
            response = client.get(f"/calendar?month=6&day={day}&{query}")
            self.assertEqual(response.status_code, 200)
            self.assertIn(f"6월 {day}일, 여행 기록 {count}개", response.text)
            self.assertEqual(response.text.count("<article>"), count)
            self.assertNotIn("Deleted", response.text)
            self.assertNotIn("Hidden", response.text)
            return response.text

        verify(4, "", 2)
        verify(4, "trip_id=1", 1)
        verify(4, "country_id=1", 0)
        verify(3, "country_id=1", 2)
        verify(3, "location_id=1", 0)
        verify(1, "trip_id=3,4", 0)
        verify(1, "trip_id=1&trip_id=2&country_id=1,2&location_id=1,2", 2)
        verify(2, "trip_id=2&country_id=2&location_id=2", 0)
        verify(2, "country_id=1&location_id=2", 0)
        html = verify(2, "trip_id=1&country_id=2&location_id=2", 1)
        self.assertIn("Other city", html)
        self.assertNotIn("Test country", html)
        self.assertIn("month=7&amp;trip_id=1&amp;country_id=2&amp;location_id=2", html)
        self.assertIn("day=3&amp;trip_id=1&amp;country_id=2&amp;location_id=2", html)

    def test_calendar_uses_country_recorded_on_city_visit(self):
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute("INSERT INTO country_list(country_id,country_name) VALUES (2,'Historic')")
            cur.execute("UPDATE trip_list SET in_date='2024-01-01',out_date='2024-01-02',"
                        "calendar_visible_yn='Y' WHERE trip_id=1")
            cur.execute("INSERT INTO trip_location_list(trip_id,country_id,location_id,location_in,location_out) "
                        "VALUES (1,2,1,'2024-01-01','2024-01-02')")
        client = app.test_client()
        options = client.get("/api/travel/options?scope=calendar").json
        self.assertEqual([row["id"] for row in options["country"]], [2])
        self.assertEqual(options["location_visits"], [{"id": 1, "trip_id": 1, "country_id": 2}])
        url = "/calendar?month=1&day=1&location_id=1&country_id="
        self.assertIn("Test city", client.get(url + "2").text)
        self.assertNotIn("Test city", client.get(url + "1").text)

    def test_calendar_migration_and_rollback(self):
        migrations = Path(__file__).resolve().parents[1] / "migrations"
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cursor:
            def apply(filename):
                for sql in (migrations / filename).read_text(encoding="utf8").split(";"):
                    if sql.strip():
                        cursor.execute(sql)

            cursor.execute("UPDATE trip_list SET trip_name='인생' WHERE trip_id IN (1, 2)")
            apply("rollback/012_calendar_visibility.sql")
            cursor.execute("SHOW COLUMNS FROM trip_list LIKE 'calendar_visible_yn'")
            self.assertIsNone(cursor.fetchone())
            apply("012_calendar_visibility.sql")
            cursor.execute("SELECT calendar_visible_yn FROM trip_list WHERE trip_id IN (1, 2) ORDER BY trip_id")
            self.assertEqual(cursor.fetchall(), (("Y",), ("Y",)))
            cursor.execute("UPDATE trip_list SET calendar_visible_yn='N' WHERE trip_id=2")
            with self.assertRaises(pymysql.MySQLError) as duplicate:
                apply("012_calendar_visibility.sql")
            # MySQL may detect either the duplicate column or the duplicate CHECK first.
            self.assertIn(duplicate.exception.args[0], (1060, 3822))
            cursor.execute("SELECT calendar_visible_yn FROM trip_list WHERE trip_id IN (1, 2) ORDER BY trip_id")
            self.assertEqual(cursor.fetchall(), (("Y",), ("N",)))
            for invalid in ("y", "n", "X", ""):
                with self.assertRaises(pymysql.MySQLError) as error:
                    cursor.execute("UPDATE trip_list SET calendar_visible_yn=%s WHERE trip_id=1", (invalid,))
                self.assertEqual(error.exception.args[0], 3819)
            cursor.execute("UPDATE trip_list SET trip_name='First trip', calendar_visible_yn='Y' WHERE trip_id=1")
            cursor.execute("UPDATE trip_list SET trip_name='Second trip', calendar_visible_yn='Y' WHERE trip_id=2")

    def test_personal_calendar_transfer(self):
        path = Path(__file__).resolve().parents[1] / "scripts" / "archive" / "once_hide_life_trip.sql"
        sql = "\n".join(line for line in path.read_text(encoding="utf8").splitlines()
                        if not line.startswith("--"))
        begin, transfer = sql.split(";", 1)
        for name, deleted, expected in (("인생", 0, "N"), ("인생", 1, "Y"), ("Other", 0, "Y")):
            with self.subTest(name=name, deleted=deleted), self.connect(self.schema) as conn, conn.cursor() as cursor:
                cursor.execute(begin)
                cursor.execute("UPDATE trip_list SET calendar_visible_yn='Y', is_deleted=0 WHERE trip_id IN (1, 2)")
                cursor.execute("UPDATE trip_list SET trip_name=%s, is_deleted=%s WHERE trip_id=1",
                               (name, deleted))
                cursor.execute("UPDATE trip_list SET trip_name='인생' WHERE trip_id=2")
                affected = None
                for statement in transfer.split(";"):
                    if statement.strip():
                        cursor.execute(statement)
                        if cursor.description and cursor.description[0][0] == "affected_rows":
                            affected = cursor.fetchone()[0]
                cursor.execute("SELECT calendar_visible_yn FROM trip_list WHERE trip_id IN (1, 2) ORDER BY trip_id")
                self.assertEqual(cursor.fetchall(), ((expected,), ("Y",)))
                self.assertEqual(affected, int(expected == "N"))
                conn.rollback()

    def test_calendar_visibility_round_trip(self):
        client = app.test_client()
        data = dict(trip_name="HiddenHoliday", in_date="2026-06-01", out_date="2026-06-02")
        self.assertEqual(client.post("/trips/add", data=data).status_code, 302)
        with self.connect(self.schema) as conn, conn.cursor() as cursor:
            cursor.execute("SELECT trip_id, calendar_visible_yn FROM trip_list WHERE trip_name='HiddenHoliday'")
            ident, flag = cursor.fetchone()
            self.assertEqual(flag, "N")
        url = "/calendar?month=6&day=1"
        self.assertNotIn("HiddenHoliday", client.get(url).text)
        self.assertIn("HiddenHoliday", client.get("/trips?trip_name=HiddenHoliday").text)
        self.assertIn("HiddenHoliday", client.get(f"/trips/{ident}").text)
        data.update(calendar_visible_yn="Y", trip_name="인생")
        self.assertEqual(client.post(f"/trips/{ident}/edit", data=data).status_code, 302)
        self.assertIn("인생", client.get(url).text)

    def post(self, conn, kind, trip_id, start="2026-06-10", end="2026-06-15", edit_id=None, target=1,
             confirmed=None, detail=False):
        self.request_context.observer = conn
        path = f"/trips/{trip_id}"
        if kind == "city":
            path += "/countries/1/locations"
            data = {"location_id": str(target), "location_in": start, "location_out": end}
            pk = "trip_location_id"
        else:
            data = {"country_id": str(target), "in_date": start, "out_date": end}
            pk = "trip_country_id"
        data["action"] = "add" if edit_id is None else "edit"
        if edit_id is not None:
            data[pk] = str(edit_id)
        with app.test_client() as client:
            if confirmed is not None:
                data["confirmed_score"] = str(confirmed)
            return client.post(path, data=data, headers={"X-Trip-Detail": "1"} if detail else {})

    def seed_country_visits(self):
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cursor:
            cursor.execute("INSERT INTO trip_country_list (trip_id, country_id) VALUES (1, 1), (2, 1)")
            return cursor.lastrowid

    def visit_count(self, kind):
        with self.connect(self.schema) as conn, conn.cursor() as cursor:
            query = {
                "country": "SELECT COUNT(*) FROM trip_country_list",
                "city": "SELECT COUNT(*) FROM trip_location_list",
            }[kind]
            cursor.execute(query)
            return cursor.fetchone()[0]

    def seed_visit(self, kind, trip_id, start, end):
        query = {
            "country": "INSERT INTO trip_country_list (trip_id, country_id, in_date, out_date) VALUES (%s, 1, %s, %s)",
            "city": "INSERT INTO trip_location_list (trip_id, country_id, location_id, location_in, location_out) VALUES (%s, 1, 1, %s, %s)",
        }[kind]
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cursor:
            cursor.execute(query, (trip_id, start, end))
            return cursor.lastrowid

    def visit_period(self, kind, visit_id):
        query = {
            "country": "SELECT in_date, out_date FROM trip_country_list WHERE trip_country_id = %s",
            "city": "SELECT location_in, location_out FROM trip_location_list WHERE trip_location_id = %s",
        }[kind]
        with self.connect(self.schema) as conn, conn.cursor() as cursor:
            cursor.execute(query, (visit_id,))
            return cursor.fetchone()

    def watch_sql(self, conn, *, before=None, after=None):
        original_cursor = conn.cursor
        executed = []

        def cursor_factory(*args, **kwargs):
            cursor = original_cursor(*args, **kwargs)
            original_execute = cursor.execute

            def execute(query, params=None):
                normalized = " ".join(query.split())
                if not executed and normalized == "SET TRANSACTION ISOLATION LEVEL READ COMMITTED":
                    # The synchronization hooks must observe the trip lock, not SET.
                    return original_execute(query, params)
                if not executed:
                    self.assertIn("FROM trip_list", normalized)
                    self.assertTrue(normalized.endswith("FOR UPDATE"), normalized)
                executed.append(normalized)
                if before:
                    before(normalized)
                result = original_execute(query, params)
                if after:
                    after(normalized)
                return result

            cursor.execute = execute
            return cursor

        conn.cursor = cursor_factory

    def delete_visit(self, conn, kind, key, confirmed=""):
        self.request_context.observer = conn
        with app.test_client() as client:
            return client.post("/trips/1/visits/delete", headers={"X-Trip-Detail": "1"},
                               data={"kind": kind, "visit_id": key, "confirmed_score": confirmed})

    def test_delete_only_empty_repeat(self):
        first = self.seed_visit("country", 1, "2026-06-01", "2026-06-05")
        second = self.seed_visit("country", 1, "2026-06-10", "2026-06-15")
        city = self.seed_visit("city", 1, "2026-06-11", "2026-06-12")
        with self.connect(self.schema, autocommit=True) as db, db.cursor() as cur:
            cur.execute("UPDATE trip_location_list SET trip_country_id=%s WHERE trip_location_id=%s", (second, city))
        self.assertEqual(self.delete_visit(self.connect(self.schema), "country", second).status_code, 409)
        self.assertTrue(self.delete_visit(self.connect(self.schema), "country", first).json["deleted"])
        self.assertIsNone(self.visit_period("country", first))
        self.assertIsNotNone(self.visit_period("country", second))
        self.assertEqual(self.visit_count("city"), 1)

    def test_pending_city_blocks_both_repeats(self):
        first = self.seed_visit("country", 1, "2026-06-01", "2026-06-05")
        second = self.seed_visit("country", 1, "2026-06-10", "2026-06-15")
        self.seed_visit("city", 1, None, None)
        for key in (first, second):
            response = self.delete_visit(self.connect(self.schema), "country", key)
            self.assertEqual(response.status_code, 409)
            self.assertIn("미확정", response.json["error"])
            self.assertIn("Test city", response.json["error"])
        self.assertEqual(self.visit_count("country"), 2)

    def rate(self, kind, key, score=None, action="save"):
        data = {"action": action, "target_id": "1"}
        if score is not None:
            data["score"] = str(score)
        with app.test_client() as client:
            return client.post(f"/trips/1/visits/{kind}/{key}/score", data=data)

    def test_rating_lifecycle(self):
        for kind, visit, plural in (("country", "country", "countries"), ("location", "city", "locations")):
            first = self.seed_visit(visit, 1, "2026-06-01", "2026-06-02")
            second = self.seed_visit(visit, 1, "2026-06-03", "2026-06-04")
            for value in (0, -1, 11, "3.5", None, "1e0", "NULL"):
                self.assertEqual(self.rate(kind, first, value).status_code, 400)
            with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
                def verify(avg, count, visits):
                    cur.execute(f"SELECT avg_score, score_count FROM {kind}_score_view WHERE {kind}_id=1")
                    self.assertEqual(cur.fetchone(), (avg, count))
                    cur.execute(f"SELECT actual_visit_count FROM {kind}_visit_count_view WHERE {kind}_id=1")
                    self.assertEqual(cur.fetchone()[0], visits)

                verify(None, 0, 1)
                insert = f"INSERT INTO trip_{kind}_score (trip_{kind}_id, {kind}_score) VALUES (%s, %s)"
                for value in (None, 0, -1, 11):
                    with self.assertRaises(pymysql.MySQLError):
                        cur.execute(insert, (first, value))
                self.assertEqual(self.rate(kind, first, 1).status_code, 303)
                with self.assertRaises(pymysql.IntegrityError):
                    cur.execute(insert, (first, 4))
                self.assertEqual(self.rate(kind, second, 10).status_code, 303)
                # Two rated visits count separately, but 013 counts DISTINCT trip_id.
                verify(5.5, 2, 1)
                with app.test_client() as client:
                    detail = client.get(f"/{plural}/1/edit?modal=detail&country_tab=trips").text
                    for label in ("5.5", "2건", " · 1</div>", " · 10</div>"):
                        self.assertIn(label, detail)
                    self.assertIn("평가 취소", client.get("/trips/1").text)
                self.rate(kind, second, 7)
                verify(4, 2, 1)
                cur.execute("UPDATE trip_list SET is_deleted=1 WHERE trip_id=1")
                try:
                    verify(None, 0, 0)
                    self.assertEqual(self.rate(kind, first, 9).status_code, 404)
                finally:
                    cur.execute("UPDATE trip_list SET is_deleted=0 WHERE trip_id=1")
                verify(4, 2, 1)
                self.rate(kind, first, action="cancel")
                verify(7, 1, 1)
                self.rate(kind, second, action="cancel")
                verify(None, 0, 1)

    def test_score_lock_timeout_and_deadlock(self):
        for kind, visit in (("country", "country"), ("location", "city")):
            key = self.seed_visit(visit, 1, None, None)
            self.assertEqual(self.rate(kind, key, 6).status_code, 303)
            for code, action in ((1205, "save"), (1213, "cancel")):
                with self.subTest(kind=kind, code=code):
                    conn = self.connect(self.schema)
                    self.request_context.observer = conn

                    def interrupt(sql):
                        if sql.startswith(("INSERT INTO trip_", "DELETE FROM trip_")):
                            raise pymysql.OperationalError(code, "injected after write")

                    self.watch_sql(conn, after=interrupt)
                    with patch.object(conn, "rollback", wraps=conn.rollback) as rollback:
                        response = self.rate(kind, key, 9, action)
                        rollback.assert_called_once_with()
                    self.assertEqual(response.status_code, 409)
                    self.assertIn(VISIT_LOCK_RETRY_MESSAGE, response.text)
                    with self.connect(self.schema) as check, check.cursor() as cur:
                        cur.execute(f"SELECT {kind}_score FROM trip_{kind}_score WHERE trip_{kind}_id=%s", (key,))
                        self.assertEqual(cur.fetchall(), ((6,),))

    def check_master_flag(self, kind, route):
        # Both valid legacy pairs must survive an unrelated 018 edit.
        table = kind + "_list"
        name = kind + "_name"
        for flag, count in (("Y", None), ("N", 77)):
            with self.subTest(flag=flag):
                with self.connect(self.schema, autocommit=True) as db, db.cursor() as cur:
                    cur.execute(f"UPDATE {table} SET unlimited_visit_yn=%s,visit_count=%s "
                                f"WHERE {kind}_id=1", (flag, count))
                new_name = f"Edited {kind} {flag}"
                form = {name: new_name, "pick_yn": "Y"}
                if kind == "location":
                    form["country_id"] = "1"
                response = app.test_client().post(f"/{route}/1/edit", data=form)
                self.assertEqual(response.status_code, 302)
                # Read committed physical values, not the LIFE-derived view.
                with self.connect(self.schema) as db, db.cursor() as cur:
                    cur.execute(f"SELECT {name},pick_yn,unlimited_visit_yn,visit_count "
                                f"FROM {table} WHERE {kind}_id=1")
                    self.assertEqual(cur.fetchone(), (new_name, "Y", flag, count))

    def test_country_edit_preserves_unlimited(self):
        self.check_master_flag("country", "countries")

    def test_location_edit_preserves_unlimited(self):
        self.check_master_flag("location", "locations")

    def test_live_counts_across_lists_details_and_search(self):
        client = app.test_client()
        targets = (("country", "countries", "Test country"), ("location", "locations", "Test city"))
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
            for kind, plural, name in targets:
                cur.execute(f"UPDATE {kind}_list SET visit_count=77")
                data = {f"{kind}_name": name, "country_id": "1",
                        "visit_count": "999"}
                self.assertEqual(client.post(f"/{plural}/1/edit", data=data).status_code, 302)
                cur.execute(f"SELECT visit_count FROM {kind}_list")
                self.assertEqual(cur.fetchone(), (77,))

            def check(expected):
                items = client.get("/api/travel/search?sort=visit_count&direction=desc").json["items"]
                self.assertEqual({i["kind"]: i["visit_count"] for i in items},
                                 {"country": expected, "location": expected})
                for kind, plural, name in targets:
                    url = f"/{plural}?sort=visit_count&direction=desc&visit_count="
                    self.assertIn(name, client.get(url + str(expected)).text)
                    self.assertNotIn(name, client.get(url + "77").text)
                    detail = client.get(f"/{plural}/1/edit?modal=detail").text
                    self.assertIn(f"<dd>{expected}</dd>", detail)
                    if kind == "country":
                        self.assertIn(f"<td>{expected}</td>", detail)

            with self.subTest(scenario="live"):
                check(0)
                for visit in ("country", "city"):
                    for trip in (1, 1, 2):
                        self.seed_visit(visit, trip, None, None)
                check(2)
                cur.execute("UPDATE trip_list SET is_deleted=1 WHERE trip_id=2")
                check(1)
                cur.execute("UPDATE trip_list SET is_deleted=0 WHERE trip_id=2")
                check(2)
            with self.subTest(scenario="life"):
                cur.execute("UPDATE trip_list SET trip_type='LIFE' WHERE trip_id=2")
                for kind, plural, name in targets:
                    url = f"/{plural}/1/edit"
                    self.assertIn("<dd>∞</dd>", client.get(url + "?modal=detail").text)
                    self.assertNotIn(name, client.get(f"/{plural}?visit_count=0").text)
                    cur.execute(f"SELECT visit_count FROM {kind}_visit_count_view")
                    self.assertEqual(cur.fetchone(), (None,))
                    cur.execute(f"SELECT visit_count FROM {kind}_list")
                    self.assertEqual(cur.fetchone(), (77,))
                cur.execute("UPDATE trip_list SET trip_type='TRIP' WHERE trip_id=2")
                check(2)

    def test_count_sort_ignores_reversed_legacy_order(self):
        client = app.test_client()
        for kind, visit, plural in (("country", "country", "countries"), ("location", "city", "locations")):
            self.seed_visit(visit, 1, None, None)
            data = {f"{kind}_name": "Other target", "country_id": "1"}
            self.assertEqual(client.post(f"/{plural}/add", data=data).status_code, 302)
            with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
                cur.execute(f"UPDATE {kind}_list SET visit_count=99 WHERE {kind}_id=2")
            for direction, ids in (("asc", [2, 1]), ("desc", [1, 2])):
                query = f"sort=visit_count&direction={direction}"
                items = client.get(f"/api/travel/search?kind={kind}&{query}").json["items"]
                self.assertEqual([item["id"] for item in items], ids)
                html = client.get(f"/{plural}?{query}").text
                self.assertLess(html.index(f"/{plural}/{ids[0]}/edit"), html.index(f"/{plural}/{ids[1]}/edit"))

    def test_score_half_up_and_distinct_trips(self):
        for kind, visit, plural in (("country", "country", "countries"), ("location", "city", "locations")):
            for point in (8, 8, 8, 9):
                key = self.seed_visit(visit, 1, None, None)
                self.assertEqual(self.rate(kind, key, point).status_code, 303)
            with self.connect(self.schema) as conn, conn.cursor() as cur:
                cur.execute(f"SELECT avg_score, score_count, actual_visit_count FROM {kind}_score_view "
                            f"JOIN {kind}_visit_count_view USING ({kind}_id) WHERE {kind}_id=1")
                self.assertEqual(cur.fetchone(), (8.25, 4, 1))
            with app.test_client() as client:
                self.assertIn("<td>8.3</td>", client.get(f"/{plural}").text)
                self.assertIn("<dd>8.3</dd>", client.get(f"/{plural}/1/edit?modal=detail").text)

    def test_travel_search_score_bounds_and_soft_delete(self):
        client = app.test_client()
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
            for kind in ("country", "location"):
                extra = ", country_id" if kind == "location" else ""
                one = ", 1" if extra else ""
                cur.execute(f"INSERT INTO {kind}_list ({kind}_id, {kind}_name{extra}) "
                            f"VALUES (2, 'Unrated'{one}), (3, 'Low'{one}), (4, 'High'{one})")
                for target, trip, score in ((1, 1, 6), (1, 2, 10), (3, 1, 5), (4, 1, 9)):
                    cur.execute(f"INSERT INTO trip_{kind}_list (trip_id, {kind}_id{extra}) "
                                f"VALUES (%s, %s{one})", (trip, target))
                    cur.execute(f"INSERT INTO trip_{kind}_score (trip_{kind}_id, {kind}_score) "
                                "VALUES (%s, %s)", (cur.lastrowid, score))

            def results(kind, query=""):
                response = client.get(f"/api/travel/search?kind={kind}&{query}")
                self.assertEqual(response.status_code, 200)
                return {item["id"]: item for item in response.json["items"]}

            for kind in ("country", "location"):
                all_items = results(kind)
                self.assertEqual(set(all_items), {1, 2, 3, 4})
                self.assertIsNone(all_items[2]["avg_score"])
                self.assertEqual(all_items[1]["avg_score_display"], "8.0")
                self.assertEqual(all_items[1]["score_count"], 2)
                self.assertEqual(set(results(kind, "min_score=6")), {1, 4})
                self.assertEqual(set(results(kind, "max_score=8")), {1, 3})
                self.assertEqual(set(results(kind, "min_score=6&max_score=8")), {1})
                self.assertEqual(set(results(kind, "min_score=8&max_score=8")), {1})
                self.assertEqual(set(results(kind, "min_score=6&max_score=8&q=Test")), {1})
                # Dict insertion order follows API order. Unrated id=2 must be last both ways.
                self.assertEqual(list(results(kind, "sort=avg_score&direction=asc")), [3, 1, 4, 2])
                self.assertEqual(list(results(kind, "sort=avg_score&direction=desc")), [4, 1, 3, 2])
                self.assertEqual(list(results(kind, "sort=avg_score&direction=desc&min_score=6")), [4, 1])
            cur.execute("UPDATE trip_list SET is_deleted=1 WHERE trip_id=2")
            for kind in ("country", "location"):
                self.assertEqual(set(results(kind, "min_score=8")), {4})
                self.assertEqual(results(kind, "min_score=6&max_score=6")[1]["avg_score_display"], "6.0")
                self.assertEqual(results(kind)[1]["score_count"], 1)
            cur.execute("UPDATE trip_list SET is_deleted=0 WHERE trip_id=2")
            for kind in ("country", "location"):
                self.assertEqual(set(results(kind, "min_score=8&max_score=8")), {1})

    def test_score_race(self):
        key = self.seed_visit("country", 1, None, None)
        barrier = Barrier(2)

        def save(value):
            barrier.wait(timeout=5)
            return self.rate("country", key, value).status_code

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(save, (2, 9))), [303, 303])
        with self.connect(self.schema) as conn, conn.cursor() as cur:
            cur.execute("SELECT country_score FROM trip_country_score")
            self.assertIn(cur.fetchall(), (((2,),), ((9,),)))

    def test_score_sort_before_rounding(self):
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute("INSERT INTO country_list (country_id, country_name) VALUES (3, 'Higher'), (4, 'Unrated')")
            cur.execute("INSERT INTO location_list (location_id, country_id, location_name) "
                        "VALUES (3, 1, 'Higher'), (4, 1, 'Unrated')")
            for kind, plural in (("country", "countries"), ("location", "locations")):
                extra = ", country_id" if kind == "location" else ""
                one = ", 1" if extra else ""
                # Both 8 and 8 + 1/21 display as 8.0.
                for target, score in [(1, 8)] + [(3, 8)] * 20 + [(3, 9)]:
                    cur.execute(f"INSERT INTO trip_{kind}_list (trip_id, {kind}_id{extra}) VALUES (1, %s{one})",
                                (target,))
                    cur.execute(f"INSERT INTO trip_{kind}_score (trip_{kind}_id, {kind}_score) VALUES (%s, %s)",
                                (cur.lastrowid, score))
                for direction in ("asc", "desc"):
                    html = app.test_client().get(f"/{plural}?sort=avg_score&direction={direction}").text
                    self.assertEqual(html.count("<td>8.0</td>"), 2)
                    html = html.split("<tbody>", 1)[1]
                    lower = html.index(">Test country</button>" if kind == "country" else ">Test city</button>")
                    higher = html.index(">Higher<")
                    self.assertEqual(lower < higher, direction == "asc")
                    self.assertLess(max(lower, higher), html.index(">Unrated<"))
                    items = app.test_client().get(
                        f"/api/travel/search?kind={kind}&sort=avg_score&direction={direction}"
                    ).json["items"]
                    self.assertEqual([item["id"] for item in items],
                                     [1, 3, 4] if direction == "asc" else [3, 1, 4])

    def test_score_target_change_and_sort(self):
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute("INSERT INTO country_list (country_id, country_name) VALUES (2, 'Other country')")
            cur.execute("INSERT INTO location_list (location_id, country_id, location_name) VALUES (2, 1, 'Other city')")
            for kind, visit, plural in (("location", "city", "locations"), ("country", "country", "countries")):
                if visit == "city":
                    self.seed_country_visits()
                else:
                    cur.execute("DELETE FROM trip_country_list")
                key = self.seed_visit(visit, 1, "2026-06-01", "2026-06-02")
                self.rate(kind, key, 8)
                for direction in ("asc", "desc"):
                    html = app.test_client().get(f"/{plural}?sort=avg_score&direction={direction}").text
                    self.assertLess(html.index("<td>8.0</td>"), html.index("<td>-</td>"))
                dates = self.post(self.connect(self.schema), visit, 1, edit_id=key, detail=True)
                self.assertTrue(dates.json["saved"])

                def check(expected):
                    cur.execute(f"SELECT {kind}_score FROM trip_{kind}_score WHERE trip_{kind}_id=%s", (key,))
                    self.assertEqual(cur.fetchone(), expected)

                check((8,))
                prompt = self.post(self.connect(self.schema), visit, 1, edit_id=key, target=2)
                self.assertEqual(prompt.status_code, 409)
                self.assertIn("평가 삭제 후 변경", prompt.text)
                for confirmed in (None, 7):
                    prompt = self.post(self.connect(self.schema), visit, 1, edit_id=key, target=2,
                                       confirmed=confirmed, detail=True)
                    self.assertEqual(prompt.status_code, 409)
                    self.assertEqual(prompt.json["confirm_score"], 8)
                    self.assertIn("기존 평가(8점)", prompt.json["message"])
                    check((8,))
                    cur.execute(f"SELECT {kind}_id FROM trip_{kind}_list WHERE trip_{kind}_id=%s", (key,))
                    self.assertEqual(cur.fetchone(), (1,))
                failed = self.connect(self.schema)

                def fail_update(sql):
                    if sql.startswith(f"UPDATE trip_{kind}_list"):
                        raise pymysql.OperationalError(1213, "test rollback")

                self.watch_sql(failed, before=fail_update)
                self.post(failed, visit, 1, edit_id=key, target=2, confirmed=8)
                check((8,))
                saved = self.post(self.connect(self.schema), visit, 1, edit_id=key, target=2,
                                  confirmed=8, detail=True)
                self.assertTrue(saved.json["saved"])
                check(None)
                self.assertEqual(self.rate(kind, key, 10).status_code, 409)

    def test_score_migration_rollback(self):
        migrations = Path(__file__).resolve().parents[1] / "migrations"
        key = self.seed_visit("country", 1, None, None)
        with self.connect(self.schema, autocommit=True) as db, db.cursor() as cur:
            cur.execute("INSERT INTO trip_country_score(trip_country_id,country_score) VALUES (%s,6)", (key,))
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
            for prefix in ("rollback/", ""):
                for sql in (migrations / prefix / "014_visit_scores.sql").read_text(encoding="utf8").split(";"):
                    if sql.strip():
                        cur.execute(sql)
                if prefix:
                    script = (migrations.parent / "scripts/check_migration_readiness.sql").read_text(encoding="utf8")
                    checks = script.split("-- D. 014", 1)[1].split("-- E. 015", 1)[0].split("\n", 1)[1]
                    conn.begin()
                    try:
                        cur.execute("INSERT INTO trip_country_score (trip_country_id, country_score) VALUES (%s, 8)",
                                    (key,))
                        for value in (None, 0, 11):
                            cur.execute("INSERT INTO trip_location_list (trip_id, country_id, location_id) "
                                        "VALUES (1, 1, 1)")
                            cur.execute("INSERT INTO trip_location_score (trip_location_id, location_score) "
                                        "VALUES (%s, %s)", (cur.lastrowid, value))
                        cur.execute("SET SESSION FOREIGN_KEY_CHECKS=0")
                        try:
                            for kind in ("country", "location"):
                                cur.execute(f"INSERT INTO trip_{kind}_score (trip_{kind}_id, {kind}_score) "
                                            "VALUES (99999, 5)")
                        finally:
                            cur.execute("SET SESSION FOREIGN_KEY_CHECKS=1")
                        results = []
                        for statement in checks.split(";"):
                            if statement.strip():
                                cur.execute(statement)
                                if "HAVING" in statement or "LEFT JOIN trip_" in statement:
                                    results.append(len(cur.fetchall()))
                        self.assertEqual(results, [1, 3, 1, 1])
                    finally:
                        conn.rollback()
                for kind in ("country", "location"):
                    cur.execute(f"SHOW INDEX FROM trip_{kind}_score WHERE Key_name <> 'PRIMARY'")
                    self.assertEqual([row[1] for row in cur.fetchall()], [int(bool(prefix))])
                    cur.execute(f"SHOW COLUMNS FROM trip_{kind}_score LIKE '{kind}_score'")
                    self.assertEqual(cur.fetchone()[2], "YES" if prefix else "NO")
                cur.execute("SELECT country_score FROM trip_country_score")
                self.assertEqual(cur.fetchall(), ((6,),))
                cur.execute("SELECT actual_visit_count FROM country_visit_count_view WHERE country_id=1")
                self.assertEqual(cur.fetchone()[0], 1)

    def test_score_partial_ddl_recovery(self):
        migrations = Path(__file__).resolve().parents[1] / "migrations"

        def statements(folder):
            sql = (migrations / folder / "014_visit_scores.sql").read_text(encoding="utf8")
            return [part.strip() for part in sql.split(";") if part.strip()]

        up, down = statements(""), statements("rollback")
        self.assertEqual((len(up), len(down)), (6, 5))
        for kind, visit in (("country", "country"), ("location", "city")):
            key = self.seed_visit(visit, 1, None, None)
            with self.connect(self.schema, autocommit=True) as db, db.cursor() as cur:
                cur.execute(f"INSERT INTO trip_{kind}_score(trip_{kind}_id,{kind}_score) VALUES (%s,7)", (key,))
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
            def run(commands):
                for command in commands:
                    cur.execute(command)

            def schema():
                tables = []
                for kind in ("country", "location"):
                    cur.execute(f"SHOW CREATE TABLE trip_{kind}_score")
                    tables.append(cur.fetchone()[1])
                    cur.execute(f"SELECT {kind}_score FROM trip_{kind}_score")
                    self.assertEqual(cur.fetchall(), ((7,),))
                    cur.execute(f"SELECT actual_visit_count FROM {kind}_visit_count_view")
                    self.assertEqual(cur.fetchall(), ((1,),))
                cur.execute("SELECT TABLE_NAME FROM information_schema.VIEWS "
                            "WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_NAME")
                return tables, cur.fetchall()

            applied = schema()
            run(down)
            baseline = schema()
            # Resume rollback from the observed state at every forward DDL boundary.
            for done in range(len(up) + 1):
                with self.subTest(applied=done):
                    run(up[:done])
                    cur.execute(down[0])
                    for offset, index in ((2, 3), (0, 1)):
                        if done > offset:
                            alter = down[index]
                            if done == offset + 1:
                                alter = "\n".join(line for line in alter.splitlines()
                                                  if "DROP FOREIGN KEY" not in line)
                            run([alter, down[index + 1]])
                    self.assertEqual(schema(), baseline)
            for done in range(len(down) + 1):
                with self.subTest(rolled_back=done):
                    run(up)
                    self.assertEqual(schema(), applied)
                    run(down[:done])
                    run(down[done:])
                    self.assertEqual(schema(), baseline)
            run(up)
            self.assertEqual(schema(), applied)

    def test_score_cascade(self):
        for kind in ("country", "location"):
            visit = "city" if kind == "location" else kind
            key = self.seed_visit(visit, 1, "2026-06-01", "2026-06-05")
            with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cursor:
                cursor.execute(f"INSERT INTO trip_{kind}_score (trip_{kind}_id, {kind}_score) VALUES (%s, 8)", (key,))
                for confirmed in ("", "7"):
                    refused = self.delete_visit(self.connect(self.schema), kind, key, confirmed)
                    self.assertEqual(refused.status_code, 409)
                response = self.delete_visit(self.connect(self.schema), kind, key, "8")
                self.assertEqual(response.status_code, 200)
                cursor.execute(f"SELECT COUNT(*) FROM trip_{kind}_score")
                self.assertEqual(cursor.fetchone()[0], 0)

    def race_delete_and_add(self, delete_first):
        key = self.seed_visit("country", 1, "2026-06-01", "2026-06-30")
        first, second = self.connect(self.schema), self.connect(self.schema)
        written, release, attempted, locked = Event(), Event(), Event(), Event()
        commit = first.commit

        def hold_commit():
            written.set()
            self.assertTrue(release.wait(5))
            commit()

        first.commit = hold_commit
        self.watch_sql(first)
        self.watch_sql(second, before=lambda query: attempted.set(), after=lambda query: locked.set())
        delete = (self.delete_visit, "country", key)
        add = (self.post, "city", 1)
        leader, follower = (delete, add) if delete_first else (add, delete)
        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(leader[0], first, *leader[1:])
            try:
                self.assertTrue(written.wait(5))
                b = pool.submit(follower[0], second, *follower[1:])
                self.assertTrue(attempted.wait(5))
                with control() as observer:
                    observe(observer, first.thread_id(), second.thread_id())
                self.assertFalse(locked.wait(0.2))
            finally:
                release.set()
            self.assertEqual(a.result(timeout=10).status_code, 200 if delete_first else 302)
            self.assertEqual(b.result(timeout=10).status_code, 404 if delete_first else 409)
            self.assertTrue(locked.is_set())
        self.assertEqual(self.visit_count("country"), 0 if delete_first else 1)
        self.assertEqual(self.visit_count("city"), 0 if delete_first else 1)
        self.assertEqual(self.sql("SELECT trip_id,country_id,trip_country_id FROM trip_location_list"),
                         [] if delete_first else [(1,1,key)])
        self.assertEqual(self.sql("SELECT trip_id,country_id,trip_country_id FROM trip_country_list"),
                         [] if delete_first else [(1,1,key)])

    def test_country_delete_serializes_city_add(self):
        with self.subTest(scenario="delete_first_keys"):
            self.race_delete_and_add(True)

    def test_city_add_serializes_country_delete(self):
        with self.subTest(scenario="add_first_keys"):
            self.race_delete_and_add(False)

    def different_trips(self, kind, *, edit=False):
        if kind == "city":
            self.seed_country_visits()
        visit_ids = [
            self.seed_visit(kind, trip_id, "2026-06-09", "2026-06-14") if edit else None
            for trip_id in (1, 2)
        ]
        checked = Barrier(2, timeout=5)

        def after(query):
            if "AS period_start" in query:
                self.assertNotIn("FOR UPDATE", query)
                checked.wait()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = []
            for trip_id, visit_id in enumerate(visit_ids, start=1):
                conn = self.connect(self.schema)
                self.watch_sql(conn, after=after)
                futures.append(pool.submit(self.post, conn, kind, trip_id, edit_id=visit_id))
            self.assertEqual([task.result(timeout=15).status_code for task in futures], [302, 302])
        self.assertEqual(self.visit_count(kind), 2)
        if edit:
            for visit_id in visit_ids:
                self.assertEqual(self.visit_period(kind, visit_id), (date(2026, 6, 10), date(2026, 6, 15)))

    def test_different_trips_can_save_countries_concurrently(self):
        self.different_trips("country")

    def test_different_trips_can_save_cities_concurrently(self):
        self.different_trips("city")

    def test_different_trips_can_edit_countries_concurrently(self):
        self.different_trips("country", edit=True)

    def test_different_trips_can_edit_cities_concurrently(self):
        self.different_trips("city", edit=True)

    def test_edit_excludes_its_own_period(self):
        self.seed_country_visits()
        for kind in ("country", "city"):
            with self.subTest(kind=kind):
                visit_id = self.seed_visit(kind, 1, "2026-06-10", "2026-06-15")
                count = self.visit_count(kind)
                response = self.post(self.connect(self.schema), kind, 1, edit_id=visit_id)
                self.assertEqual(response.status_code, 302)
                self.assertEqual(self.visit_count(kind), count)
                self.assertEqual(self.visit_period(kind, visit_id), (date(2026, 6, 10), date(2026, 6, 15)))

    def test_edit_rejects_overlap_with_another_visit(self):
        self.seed_country_visits()
        for kind in ("country", "city"):
            with self.subTest(kind=kind):
                visit_id = self.seed_visit(kind, 1, "2026-06-01", "2026-06-05")
                other_id = self.seed_visit(kind, 1, "2026-06-12", "2026-06-18")
                response = self.post(self.connect(self.schema), kind, 1, edit_id=visit_id)
                self.assertEqual(response.status_code, 200)
                self.assertIn("중복되거나 겹치는 방문 기간", response.text)
                self.assertEqual(self.visit_period(kind, visit_id), (date(2026, 6, 1), date(2026, 6, 5)))
                self.assertEqual(self.visit_period(kind, other_id), (date(2026, 6, 12), date(2026, 6, 18)))

    def same_trip(self, kind, second_start, second_end):
        if kind == "city":
            self.seed_country_visits()
        first = self.connect(self.schema)
        second = self.connect(self.schema)
        first_written, allow_commit = Event(), Event()
        second_attempted, second_locked = Event(), Event()
        original_commit = first.commit

        def hold_commit():
            first_written.set()
            self.assertTrue(allow_commit.wait(5))
            original_commit()

        def before_lock(query):
            if query.endswith("FOR UPDATE"):
                second_attempted.set()

        def after_lock(query):
            if query.endswith("FOR UPDATE"):
                second_locked.set()

        first.commit = hold_commit
        self.watch_sql(first)
        self.watch_sql(second, before=before_lock, after=after_lock)
        with ThreadPoolExecutor(max_workers=2) as pool:
            first_request = pool.submit(self.post, first, kind, 1)
            try:
                self.assertTrue(first_written.wait(5))
                second_request = pool.submit(self.post, second, kind, 1, second_start, second_end)
                self.assertTrue(second_attempted.wait(5))
                self.assertFalse(second_locked.wait(0.2))
            finally:
                allow_commit.set()
            self.assertEqual(first_request.result(timeout=10).status_code, 302)
            response = second_request.result(timeout=10)
            self.assertEqual(response.status_code, 200)
            self.assertIn("중복되거나 겹치는 방문 기간", response.text)
        self.assertEqual(self.visit_count(kind), 1)

    def test_same_trip_rejects_simultaneous_duplicate(self):
        self.same_trip("country", "2026-06-10", "2026-06-15")
        self.same_trip("city", "2026-06-10", "2026-06-15")

    def test_same_trip_rejects_simultaneous_overlap(self):
        self.same_trip("country", "2026-06-12", "2026-06-18")
        self.same_trip("city", "2026-06-12", "2026-06-18")

    def test_parent_lock_timeout_rolls_back_and_preserves_add_input(self):
        self.seed_country_visits()
        for kind, count in (("country", 2), ("city", 0)):
            with self.subTest(kind=kind, scenario=kind+"_timeout_retry"):
                conn = self.connect(self.schema)
                with conn.cursor() as cursor:
                    cursor.execute("SET SESSION innodb_lock_wait_timeout = 1")
                with self.connect(self.schema) as blocker, blocker.cursor() as cursor:
                    cursor.execute("SELECT trip_id FROM trip_list WHERE trip_id = 1 FOR UPDATE")
                    rollback = conn.rollback
                    errors = []

                    def record_rollback():
                        errors.append(sys.exception().args[0])
                        rollback()

                    with patch.object(conn, "rollback", side_effect=record_rollback):
                        with control() as observer:
                            job = background(lambda: self.post(conn, kind, 1))
                            observe(observer, blocker.thread_id(), conn.thread_id(), timeout=2)
                            response = job.result(5)
                    self.assertEqual(errors, [1205])
                self.assert_retry_form(response)
                self.assertEqual(self.visit_count(kind), count)
                retry = self.post(self.connect(self.schema), kind, 1)
                self.assertEqual(retry.status_code, 302)
                self.assertEqual(self.visit_count(kind), count+1)
                if kind == "country":
                    self.sql("DELETE FROM trip_country_list WHERE in_date='2026-06-10'")

    def test_edit_lock_timeout_rolls_back_and_preserves_input(self):
        self.seed_country_visits()
        for kind in ("country", "city"):
            with self.subTest(kind=kind):
                visit_id = self.seed_visit(kind, 1, "2026-06-01", "2026-06-05")
                lock_child = {
                    "country": "SELECT trip_country_id FROM trip_country_list WHERE trip_country_id = %s FOR UPDATE",
                    "city": "SELECT trip_location_id FROM trip_location_list WHERE trip_location_id = %s FOR UPDATE",
                }[kind]
                conn = self.connect(self.schema)
                with conn.cursor() as cursor:
                    cursor.execute("SET SESSION innodb_lock_wait_timeout = 1")
                rollback = conn.rollback
                errors = []

                def record_rollback():
                    errors.append(sys.exception().args[0])
                    rollback()

                with self.connect(self.schema) as blocker, blocker.cursor() as cursor:
                    cursor.execute(lock_child, (visit_id,))
                    with patch.object(conn, "rollback", side_effect=record_rollback):
                        response = self.post(conn, kind, 1, edit_id=visit_id)
                self.assertEqual(errors, [1205])
                self.assert_retry_form(response)
                self.assertEqual(self.visit_period(kind, visit_id), (date(2026, 6, 1), date(2026, 6, 5)))

    def test_edit_deadlock_rolls_back_and_preserves_input(self):
        locked = Barrier(2, timeout=5)

        def deadlock(first, second):
            with self.connect(self.schema) as conn, conn.cursor() as cursor:
                query = "SELECT trip_id FROM trip_list WHERE trip_id = %s FOR UPDATE"
                cursor.execute(query, (first,))
                locked.wait()
                try:
                    cursor.execute(query, (second,))
                except pymysql.err.OperationalError as exc:
                    return exc.args
                finally:
                    conn.rollback()
            return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(deadlock, 1, 2)
            second = pool.submit(deadlock, 2, 1)
            errors = [result for task in (first, second) if (result := task.result(timeout=15))]
        self.assertEqual([error[0] for error in errors], [1213])

        # Replay the server error in each real edit transaction after its UPDATE.
        # Either deadlock participant can be the victim, independent of the route.
        self.seed_country_visits()
        for kind in ("country", "city"):
            with self.subTest(kind=kind):
                visit_id = self.seed_visit(kind, 1, "2026-06-01", "2026-06-05")
                conn = self.connect(self.schema)
                with patch.object(conn, "commit", side_effect=pymysql.err.OperationalError(*errors[0])) as commit:
                    with patch.object(conn, "rollback", wraps=conn.rollback) as rollback:
                        response = self.post(conn, kind, 1, edit_id=visit_id)
                        commit.assert_called_once_with()
                        rollback.assert_called_once_with()
                self.assert_retry_form(response)
                self.assertEqual(self.visit_period(kind, visit_id), (date(2026, 6, 1), date(2026, 6, 5)))

    def assert_retry_form(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertIn(VISIT_LOCK_RETRY_MESSAGE, response.text)
        self.assertIn('value="2026-06-10"', response.text)
        self.assertIn('value="2026-06-15"', response.text)
        self.assertIn('value="1" selected', response.text)

    def test_null_dates_render_as_empty_inputs_and_missing_dates(self):
        self.seed_country_visits()
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cursor:
            cursor.execute("INSERT INTO trip_location_list (trip_id, country_id, location_id) VALUES (1, 1, 1)")
        with app.test_client() as client:
            for path in ("/trips/1", "/trips/1/countries/1/locations"):
                with self.subTest(path=path):
                    response = client.get(path)
                    self.assertEqual(response.status_code, 200)
                    self.assertNotIn('value="None"', response.text)
                    if path == "/trips/1":
                        self.assertIn('data-start="" data-end=""', response.text)
                        self.assertIn("일정 미입력", response.text)
                        self.assertIn('name="in_date" value=""', response.text)
                        continue
                    self.assertRegex(response.text, r'form="edit-location-\d+" value=""')
                    self.assertEqual(response.text.count("<dd>—</dd>"), 2)

    def seed_order(self):
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
            migrations = Path(__file__).resolve().parents[1] / "migrations"
            cur.execute((migrations / "rollback/015_city_order.sql").read_text(encoding="utf8"))
            cur.execute("INSERT INTO trip_country_list(trip_id,country_id) VALUES (1,1)")
            for key in range(2, 7):
                cur.execute("INSERT INTO location_list(location_id,country_id,location_name) VALUES (%s,1,%s)",
                            (key, f"City {key}"))
            for key, day in enumerate((1, 2, 1, 2, None), 1):
                start = date(2026, 1, day) if day else None
                cur.execute("INSERT INTO trip_location_list(trip_id,country_id,location_id,location_in,location_out) "
                            "VALUES (1,1,%s,%s,%s)", (key, start, start))
            cur.execute("INSERT INTO trip_location_score(trip_location_id,location_score) VALUES (1,8)")
            cur.execute("SELECT trip_location_id FROM trip_location_list "
                        "ORDER BY location_in IS NULL, location_in, trip_location_id")
            before = [row[0] for row in cur.fetchall()]
            cur.execute((migrations / "015_city_order.sql").read_text(encoding="utf8"))
            cur.execute("UPDATE trip_location_list SET trip_country_id=1")
            return before

    def order_snapshot(self):
        response = app.test_client().get("/trips/1")
        self.assertEqual(response.status_code, 200)
        html = response.text
        return (re.search(r'data-version="(\w+)"', html)[1],
                [int(key) for key in re.findall(r'data-open="city"[^>]+data-key="(\d+)"', html)])

    def post_order(self, groups, status=200):
        version, _ = self.order_snapshot()
        response = app.test_client().post("/trips/1/city-order", json=dict(version=version, groups=groups))
        self.assertEqual(response.status_code, status)

    def ranks(self):
        with self.connect(self.schema) as conn, conn.cursor() as cur:
            cur.execute("SELECT trip_location_id, sort_order FROM trip_location_list WHERE trip_id=1")
            return dict(cur.fetchall())

    def test_order_after_country_period_merge(self):
        self.seed_order()
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute("UPDATE trip_country_list SET in_date='2026-01-01', out_date='2026-01-01'")
            cur.execute("INSERT INTO trip_country_list(trip_id,country_id,in_date,out_date) "
                        "VALUES (1,1,'2026-01-04','2026-01-05')")
            cur.execute("UPDATE trip_location_list SET trip_country_id=NULL WHERE location_id=5")
            # Visits 2 and 4 end outside the first period, so they start in the pending group.
            cur.execute("UPDATE trip_location_list SET location_in='2026-01-01', trip_country_id=NULL WHERE location_id IN (2,4)")
        with self.subTest(scenario="pending"):
            self.post_order([[3, 1], [4, 2]])
            self.assertEqual(self.order_snapshot()[1], [3, 1, 4, 2, 5])
            response = app.test_client().post("/trips/1", data=dict(
                action="edit", trip_country_id=1, country_id=1, in_date="2026-01-01", out_date="2026-01-02"))
            self.assertEqual(response.status_code, 302)
            self.assertEqual(self.ranks(), {1: 2, 2: 2, 3: 1, 4: 1, 5: None})
            self.assertEqual(self.order_snapshot()[1], [3, 1, 4, 2, 5])
        with self.subTest(scenario="linked"):
            with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
                cur.execute("UPDATE trip_location_list SET trip_country_id=1 WHERE trip_country_id IS NULL AND location_id IN (2,4)")
                self.assertEqual(cur.rowcount, 2)
            self.assertEqual(self.order_snapshot()[1], [3, 4, 1, 2, 5])
            self.post_order([[4, 3, 1, 2]])
            self.assertEqual(self.ranks(), {4: 1, 3: 2, 1: 3, 2: 4, 5: None})

    def test_order_rollback_after_save(self):
        before = self.seed_order()
        self.post_order([[3, 1], [4, 2]])
        self.assertEqual(self.ranks()[3], 1)
        migrations = Path(__file__).resolve().parents[1] / "migrations"
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute((migrations / "rollback/015_city_order.sql").read_text(encoding="utf8"))
            cur.execute("SHOW COLUMNS FROM trip_location_list LIKE 'sort_order'")
            self.assertIsNone(cur.fetchone())
            cur.execute("SELECT trip_location_id FROM trip_location_list "
                        "ORDER BY location_in IS NULL, location_in, trip_location_id")
            self.assertEqual([row[0] for row in cur.fetchall()], before)
            cur.execute("SELECT trip_location_id, location_score FROM trip_location_score")
            self.assertEqual(cur.fetchall(), ((1, 8),))
            cur.execute((migrations / "015_city_order.sql").read_text(encoding="utf8"))
        self.assertEqual(self.order_snapshot()[1], before)
        self.assertEqual(self.ranks(), dict.fromkeys(before))

    def test_order_on_country_locations_page(self):
        self.seed_order()
        self.post_order([[3, 1], [4, 2]])
        response = app.test_client().get("/trips/1/countries/1/locations")
        self.assertEqual(response.status_code, 200)
        # This page historically sorts NULL dates first.
        self.assertEqual(re.findall(r'id="edit-location-(\d+)"', response.text), ["5", "3", "1", "4", "2"])

    def test_order_excludes_same_day_country_mismatch(self):
        self.seed_order()
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute("INSERT INTO country_list(country_id,country_name) VALUES (2,'Other')")
            cur.execute("UPDATE location_list SET country_id=2 WHERE location_id=6")
            cur.execute("INSERT INTO trip_location_list(trip_id,country_id,location_id,location_in) "
                        "VALUES (1,1,6,'2026-01-01')")
        html = app.test_client().get("/trips/1").text
        warning = html.split('<article role="alert">')[1].split('</article>')[0]
        self.assertIn('data-key="6"', warning)
        self.assertNotIn('class="td-moves"', warning)
        self.post_order([[6, 3, 1], [4, 2]], 400)
        self.assertEqual(self.ranks(), dict.fromkeys(range(1, 7)))
        self.post_order([[3, 1], [4, 2]])
        self.assertEqual(self.order_snapshot()[1], [3, 1, 4, 2, 5, 6])
        self.assertIsNone(self.ranks()[6])

    def test_city_order(self):
        before = self.seed_order()
        client = app.test_client()

        def records():
            with self.connect(self.schema) as conn, conn.cursor() as cur:
                cur.execute("SELECT trip_location_id, location_id, location_in, location_out, stayed_day, "
                            "location_score, actual_visit_count FROM trip_location_list "
                            "LEFT JOIN trip_location_score USING(trip_location_id) "
                            "JOIN location_visit_count_view USING(location_id) ORDER BY trip_location_id")
                return cur.fetchall()

        original = records()
        version, ids = self.order_snapshot()
        self.assertEqual(ids, before)
        url = "/trips/1/city-order"
        for groups in ([], [[1, 3]], [[3, 1], [2, 2]], [[2, 3], [1, 4]], [[True, 3], [2, 4]],
                       [[3, 1], [2, 5]], [[3, 1], [2, 999]]):
            self.assertEqual(client.post(url, json=dict(version=version, groups=groups)).status_code, 400)
        self.assertEqual(self.order_snapshot(), (version, before))
        body = dict(version=version, groups=[[3, 1], [4, 2]])
        # Fail after the first real UPDATE and verify rollback from a fresh connection.
        def interrupted(cursor, query, params):
            cursor.execute(query, params[0])
            self.assertEqual(cursor.rowcount, 1)
            raise pymysql.OperationalError(1205, "simulated lock timeout")

        with self.subTest(scenario="partial_rollback"):
            with patch.object(pymysql.cursors.DictCursor, "executemany", interrupted):
                self.assertEqual(client.post(url, json=body).status_code, 409)
            self.assertEqual(self.order_snapshot(), (version, before))

        barrier = Barrier(2)

        def save(_):
            barrier.wait(timeout=5)
            return app.test_client().post(url, json=body).status_code

        with self.subTest(scenario="retry_pair"):
            with ThreadPoolExecutor(2) as pool:
                self.assertEqual(sorted(pool.map(save, range(2))), [200, 409])
            self.assertEqual(records(), original)
            version, ids = self.order_snapshot()
            self.assertEqual(ids, [3, 1, 4, 2, 5])
        path = "/trips/1/countries/1/locations"
        form = dict(action="add", location_id=6, location_in="2026-01-01", location_out="2026-01-01")
        self.assertEqual(client.post(path, data=form).status_code, 302)
        self.assertEqual(self.order_snapshot()[1], [3, 1, 6, 4, 2, 5])
        self.assertEqual(client.post(url, json=dict(body, version=version)).status_code, 409)
        form.update(action="edit", trip_location_id=3, location_id=3,
                    location_in="2026-01-02", location_out="2026-01-02")
        self.assertEqual(client.post(path, data=form).status_code, 302)
        self.assertIsNone(self.ranks()[3])
        self.assertEqual(self.order_snapshot()[1], [1, 6, 4, 2, 3, 5])
        response = client.post("/trips/1/visits/delete", headers={"X-Trip-Detail": "1"},
                               data=dict(kind="location", visit_id=4))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.order_snapshot()[1], [1, 6, 2, 3, 5])
