"""Visit deletion on the disposable 018 MySQL schema."""
import os
import unittest
from unittest.mock import patch

import pymysql
import test_visit_mysql as mysql
from app import app
from purpose_018 import classify_parent


@unittest.skipUnless(os.getenv("TRAVEL_TEST_MYSQL") == "1", "requires isolated MySQL")
class VisitDeletionTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.queries = []
        fixture = mysql.VisitMySQLTest()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.fixture = fixture
        self.db = fixture.connect(fixture.schema, autocommit=True, cursorclass=pymysql.cursors.DictCursor)
        self.addCleanup(self.db.close)
        self.script("""
            DELETE FROM location_list;
            DELETE FROM country_list;
            INSERT INTO country_list(country_id,country_name,visit_count,visit_status) VALUES (3,'Korea',8,'TRIP');
            INSERT INTO location_list(location_id,country_id,location_name,visit_count,visit_status)
                VALUES (4,3,'Seoul',5,'WORK');
            INSERT INTO trip_country_list(trip_country_id,trip_id,country_id,in_date,out_date,stayed_day)
                VALUES (10,1,3,'2026-01-01','2026-01-05',4),(11,1,3,'2026-02-01','2026-02-05',4);
            INSERT INTO trip_location_list(trip_location_id,trip_id,country_id,location_id,location_in,
                location_out,stayed_day,trip_country_id) VALUES
                (20,1,3,4,'2026-02-02','2026-02-03',1,11),(21,1,3,4,'2026-02-04','2026-02-05',1,11);
        """)
        self.enterContext(patch("app.get_connection", side_effect=self.observed_connection))

    def execute(self, sql):
        cursor = self.db.cursor()
        self.addCleanup(cursor.close)
        cursor.execute(sql)
        return cursor

    def script(self, sql):
        for statement in sql.split(";"):
            if statement.strip():
                self.execute(statement)

    def observed_connection(self):
        conn = self.fixture.connect(self.fixture.schema)
        original = conn.cursor

        def cursor(*args, **kwargs):
            cur = original(*args, **kwargs)
            run = cur.execute

            def record(sql, params=None):
                self.queries.append(" ".join(sql.split()))
                return run(sql, params)

            cur.execute = record
            return cur

        conn.cursor = cursor
        return conn

    def delete(self, kind, key, trip=1):
        return self.client.post(f"/trips/{trip}/visits/delete",
                                headers={"X-Trip-Detail": "1"},
                                data={"kind": kind, "visit_id": key})

    def test_rating_warning_data_is_per_visit(self):
        self.execute("INSERT INTO trip_country_score(trip_country_id,country_score) VALUES (10, 8)")
        self.execute("INSERT INTO trip_location_score(trip_location_id,location_score) VALUES (20, 10)")
        html = self.client.get("/trips/1").text
        for key, target, score in ((10, 3, "8"), (11, 3, ""), (20, 4, "10"), (21, 4, "")):
            self.assertIn(f'data-key="{key}" data-value="{target}" data-score="{score}"', html)

    def test_city_delete_preserves_repeat_and_blocks_duplicate(self):
        self.assertEqual(self.delete("location", 20).json, {"deleted": True})
        self.assertIn("FROM trip_list WHERE trip_id = %s AND is_deleted = 0 FOR UPDATE",
                      self.queries[1])
        self.assertEqual(self.delete("location", 20).status_code, 404)
        html = self.client.get("/trips/1").text
        self.assertNotIn('data-key="20"', html)
        self.assertIn('data-key="21"', html)
        self.assertIn("<strong>1개 도시</strong>", html)

    def test_empty_visit_only_and_sequence(self):
        self.assertEqual(self.delete("country", 10).json, {"deleted": True})
        self.assertEqual(self.delete("country", 10).status_code, 404)
        html = self.client.get("/trips/1").text
        self.assertNotIn('data-key="10"', html)
        self.assertIn('data-key="11"', html)
        self.assertIn("<b>01</b>", html)
        self.assertEqual(html.count('data-open="city"'), 2)

    def test_children_block_country(self):
        response = self.delete("country", 11)
        self.assertEqual(response.status_code, 409)
        self.assertIn("방문 도시", response.json["error"])
        self.assertFalse(any(q.startswith("DELETE") for q in self.queries))

    def test_unassigned_city_blocks_empty_visit(self):
        self.execute("UPDATE trip_location_list SET trip_country_id=NULL, location_in=NULL WHERE trip_location_id=20")
        self.db.commit()
        response = self.delete("country", 10)
        self.assertEqual(response.status_code, 409)
        self.assertIn("미확정", response.json["error"])
        self.assertIn("Seoul", response.json["error"])

    def test_single_visit_owns_missing_and_out_of_range_dates(self):
        self.execute("UPDATE trip_location_list SET trip_country_id=NULL")
        self.execute("DELETE FROM trip_country_list WHERE trip_country_id=11")
        self.execute("UPDATE trip_location_list SET location_in=NULL WHERE trip_location_id=20")
        with self.subTest(scenario="pending"):
            self.assertIn("방문 회차 미확정", self.client.get("/trips/1").text)
        with self.subTest(scenario="unique"):
            parents = self.execute("SELECT trip_country_id AS visit_id,trip_id,country_id,in_date AS start,out_date AS end FROM trip_country_list").fetchall()
            for city in self.execute("SELECT trip_id,country_id,location_in AS start,location_out AS end FROM trip_location_list").fetchall():
                self.assertEqual(classify_parent(city, parents), (10, "unique"))
        with self.subTest(scenario="owned"):
            self.execute("UPDATE trip_location_list SET trip_country_id=10")
            html = self.client.get("/trips/1").text
            self.assertEqual(html.split("</details>")[0].count('data-open="city"'), 2)
            self.assertNotIn("방문 회차 미확정", html)
            response = self.delete("country", 10)
            self.assertEqual(response.status_code, 409)
            self.assertIn("Seoul", response.json["error"])

    def test_changed_master_country_warns_once_and_preserves_visit_ownership(self):
        self.script("""
            INSERT INTO country_list(country_id,country_name,pick_yn) VALUES (5,'Japan','Y');
            UPDATE location_list SET country_id=5 WHERE location_id=4;
        """)
        html = self.client.get("/trips/1").text
        cards, warning = html.split("방문 도시 국가 정보 불일치")
        self.assertIn("<strong>1개 도시</strong>", cards)
        self.assertNotIn('data-open="city"', cards)
        self.assertEqual(warning.count('data-open="city"'), 2)
        self.assertEqual(warning.count('data-key="20"'), 1)
        self.assertIn('data-editable="0"', warning)
        self.assertIn("현재 등록 · Japan", warning)
        self.assertEqual(self.delete("country", 11).status_code, 409)
        self.assertEqual(self.delete("country", 10).status_code, 200)
        self.assertEqual(self.delete("location", 20).status_code, 200)
        self.assertEqual(self.delete("location", 21).status_code, 200)
        self.assertEqual(self.delete("country", 11).status_code, 200)
        self.assertEqual(self.execute("SELECT country_id FROM location_list").fetchone()["country_id"], 5)

    def test_pending_mismatch_is_not_rendered_twice(self):
        self.script("""
            INSERT INTO country_list(country_id,country_name,pick_yn) VALUES (5,'Japan','Y');
            UPDATE location_list SET country_id=5 WHERE location_id=4;
            UPDATE trip_location_list SET trip_country_id=NULL, location_in=NULL;
        """)
        html = self.client.get("/trips/1").text
        self.assertEqual(html.count('data-key="20"'), 1)
        self.assertNotIn("방문 회차 미확정</h3>", html)
        for key in (10, 11):
            response = self.delete("country", key)
            self.assertEqual(response.status_code, 409)
            self.assertIn("미확정", response.json["error"])

    def test_wrong_trip_invalid_and_deleted(self):
        for kind, key in (("country", 10), ("location", 20)):
            self.assertEqual(self.delete(kind, key, trip=2).status_code, 404)
            self.assertEqual(self.delete(kind, "bad").status_code, 400)
        self.execute("UPDATE trip_list SET is_deleted=1 WHERE trip_id=1")
        self.db.commit()
        self.assertEqual(self.delete("location", 20).status_code, 404)
        self.assertEqual(len(self.execute("SELECT * FROM trip_location_list").fetchall()), 2)
        self.assertEqual(len(self.execute("SELECT * FROM trip_country_list").fetchall()), 2)

    def test_empty_states_and_masters(self):
        for key in (20, 21):
            self.assertEqual(self.delete("location", key).status_code, 200)
        html = self.client.get("/trips/1").text
        self.assertIn("<strong>0개 도시</strong>", html)
        self.assertIn("등록된 방문 도시가 없습니다.", html)
        for key in (10, 11):
            self.assertEqual(self.delete("country", key).status_code, 200)
        html = self.client.get("/trips/1").text
        self.assertIn("<strong>0개국</strong>", html)
        self.assertIn("등록된 방문 국가가 없습니다.", html)
        self.assertEqual(self.execute("SELECT visit_count, visit_status FROM country_list").fetchone(),
                         {"visit_count": 8, "visit_status": "TRIP"})
        self.assertEqual(self.execute("SELECT visit_count, visit_status FROM location_list").fetchone(),
                         {"visit_count": 5, "visit_status": "WORK"})

    def test_reject_ambiguous_or_unconfirmed_request(self):
        self.assertEqual(self.delete("location", "2_0").status_code, 400)
        self.assertEqual(self.delete("location", ["20", "21"]).status_code, 400)
        self.assertEqual(self.client.post("/trips/1/visits/delete",
                         data={"kind": "location", "visit_id": "20"}).status_code, 400)
        self.assertEqual(self.queries, [])

    def test_failed_commit_rolls_back(self):
        for error in (pymysql.err.OperationalError(1213, "lock"),
                      pymysql.err.IntegrityError(1451, "reference")):
            writer = self.observed_connection()
            with patch("app.get_connection", return_value=writer), patch.object(
                    writer, "commit", side_effect=error) as commit, patch.object(
                    writer, "rollback", wraps=writer.rollback) as rollback:
                self.assertEqual(self.delete("location", 20).status_code, 409)
                commit.assert_called_once()
                rollback.assert_called()
            self.assertIsNotNone(self.execute(
                "SELECT * FROM trip_location_list WHERE trip_location_id=20").fetchone())
