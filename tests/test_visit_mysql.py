"""Opt-in HTTP integration tests against a disposable MySQL schema."""

import os
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, Event, local
from unittest.mock import patch
from uuid import uuid4

import pymysql

import config
from app import VISIT_LOCK_RETRY_MESSAGE, app


@unittest.skipUnless(os.getenv("TRAVEL_TEST_MYSQL") == "1", "opt-in MySQL integration tests")
class VisitMySQLTest(unittest.TestCase):
    @classmethod
    def connect(cls, database=None, **kwargs):
        return pymysql.connect(
            host=config.DB_HOST, user=config.DB_USER, password=config.DB_PASSWORD,
            database=database, connect_timeout=5, read_timeout=15, **kwargs,
        )

    @classmethod
    def setUpClass(cls):
        cls.schema = f"travel_visit_test_{uuid4().hex}"
        with cls.connect(autocommit=True) as conn, conn.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE `{cls.schema}`")
        cls.addClassCleanup(cls.drop_schema)
        migrations = Path(__file__).resolve().parents[1] / "migrations"
        with cls.connect(cls.schema, autocommit=True) as conn, conn.cursor() as cursor:
            cursor.execute("SELECT VERSION(), @@transaction_isolation")
            version, isolation = cursor.fetchone()
            print(f"MySQL {version}, transaction isolation: {isolation}")
            for filename in (
                "baseline_009.sql", "010_add_country_name_unique.sql",
                "011_add_trip_is_deleted_constraints.sql",
            ):
                sql = (migrations / filename).read_text(encoding="utf-8")
                sql = "\n".join(line for line in sql.splitlines() if not line.startswith("--"))
                for statement in sql.split(";"):
                    if statement.strip():
                        cursor.execute(statement)
            cursor.execute("INSERT INTO country_list (country_id, country_name) VALUES (1, 'Test country')")
            cursor.execute("INSERT INTO location_list (location_id, country_id, location_name) VALUES (1, 1, 'Test city')")
            cursor.execute("INSERT INTO trip_list (trip_id, trip_name) VALUES (1, 'First trip'), (2, 'Second trip'), (3, 'Guard row')")

    @classmethod
    def drop_schema(cls):
        with cls.connect(autocommit=True) as conn, conn.cursor() as cursor:
            cursor.execute(f"DROP DATABASE `{cls.schema}`")

    def setUp(self):
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cursor:
            cursor.execute("DELETE FROM trip_location_list")
            cursor.execute("DELETE FROM trip_country_list")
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

    def post(self, conn, kind, trip_id, start="2026-06-10", end="2026-06-15", edit_id=None):
        self.request_context.observer = conn
        path = f"/trips/{trip_id}"
        if kind == "city":
            path += "/countries/1/locations"
            data = {"location_id": "1", "location_in": start, "location_out": end}
            pk = "trip_location_id"
        else:
            data = {"country_id": "1", "in_date": start, "out_date": end}
            pk = "trip_country_id"
        data["action"] = "add" if edit_id is None else "edit"
        if edit_id is not None:
            data[pk] = str(edit_id)
        with app.test_client() as client:
            return client.post(path, data=data)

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

    def watch_sql(self, conn, *, before=None, after=None):
        original_cursor = conn.cursor
        executed = []

        def cursor_factory(*args, **kwargs):
            cursor = original_cursor(*args, **kwargs)
            original_execute = cursor.execute

            def execute(query, params=None):
                normalized = " ".join(query.split())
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

    def different_trips(self, kind):
        if kind == "city":
            self.seed_country_visits()
        checked = Barrier(2, timeout=5)

        def after(query):
            if "AS period_start" in query:
                self.assertNotIn("FOR UPDATE", query)
                checked.wait()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = []
            for trip_id in (1, 2):
                conn = self.connect(self.schema)
                self.watch_sql(conn, after=after)
                futures.append(pool.submit(self.post, conn, kind, trip_id))
            self.assertEqual([task.result(timeout=15).status_code for task in futures], [302, 302])
        self.assertEqual(self.visit_count(kind), 2)

    def test_different_trips_can_save_countries_concurrently(self):
        self.different_trips("country")

    def test_different_trips_can_save_cities_concurrently(self):
        self.different_trips("city")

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
            with self.subTest(kind=kind):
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
                        response = self.post(conn, kind, 1)
                    self.assertEqual(errors, [1205])
                self.assert_retry_form(response)
                self.assertEqual(self.visit_count(kind), count)

    def test_deadlock_rolls_back_and_preserves_edit_input(self):
        visit_id = self.seed_country_visits()
        conn = self.connect(self.schema)
        editing = Event()
        errors = []

        def observe_statement(query):
            if query.startswith("UPDATE trip_country_list"):
                editing.set()

        self.watch_sql(conn, before=observe_statement)
        original_rollback = conn.rollback

        def observe_rollback():
            errors.append(sys.exception().args[0])
            original_rollback()

        conn.rollback = observe_rollback
        with self.connect(self.schema) as blocker, blocker.cursor() as cursor:
            # Give the blocker more changed rows so InnoDB chooses the save as victim.
            cursor.execute("UPDATE trip_list SET trip_memo = 'locked' WHERE trip_id IN (2, 3)")
            cursor.execute("UPDATE trip_country_list SET stayed_day = 99 WHERE trip_country_id = %s", (visit_id,))
            with ThreadPoolExecutor(max_workers=1) as pool:
                request = pool.submit(self.post, conn, "country", 1, edit_id=visit_id)
                try:
                    self.assertTrue(editing.wait(5))
                    cursor.execute("SELECT trip_id FROM trip_list WHERE trip_id = 1 FOR UPDATE")
                finally:
                    blocker.rollback()
                self.assert_retry_form(request.result(timeout=10))
        self.assertEqual(errors, [1213])
        with self.connect(self.schema) as verify, verify.cursor() as cursor:
            cursor.execute("SELECT in_date, out_date FROM trip_country_list WHERE trip_country_id = %s", (visit_id,))
            self.assertEqual(cursor.fetchone(), (None, None))

    def assert_retry_form(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertIn(VISIT_LOCK_RETRY_MESSAGE, response.text)
        self.assertIn('value="2026-06-10"', response.text)
        self.assertIn('value="2026-06-15"', response.text)
        self.assertIn('value="1" selected', response.text)

    def test_null_dates_render_as_empty_inputs_and_dashes(self):
        self.seed_country_visits()
        with self.connect(self.schema, autocommit=True) as conn, conn.cursor() as cursor:
            cursor.execute("INSERT INTO trip_location_list (trip_id, country_id, location_id) VALUES (1, 1, 1)")
        with app.test_client() as client:
            for path in ("/trips/1", "/trips/1/countries/1/locations"):
                with self.subTest(path=path):
                    response = client.get(path)
                    self.assertEqual(response.status_code, 200)
                    self.assertNotIn('value="None"', response.text)
                    self.assertRegex(response.text, r'form="edit-(country|location)-\d+" value=""')
                    self.assertEqual(response.text.count("<dd>—</dd>"), 2)
