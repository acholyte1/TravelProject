"""Exercise the Flask routes with isolated, in-memory visit data only."""
import sqlite3
import unittest
from unittest.mock import patch

import pymysql

from app import app


class MemoryCursor(sqlite3.Cursor):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def execute(self, sql, params=()):
        self.connection.queries.append(" ".join(sql.split()))
        return super().execute(sql.replace("%s", "?").replace(" FOR UPDATE", ""), params)


class MemoryConnection(sqlite3.Connection):
    def cursor(self, *args):
        return super().cursor(factory=MemoryCursor)

    def close(self):
        # Keep the fixture alive across the delete and subsequent GET.
        pass


class VisitDeletionTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        db = self.db = sqlite3.connect(":memory:", factory=MemoryConnection)
        self.addCleanup(sqlite3.Connection.close, db)
        db.queries = []
        db.row_factory = lambda cur, row: dict(zip((d[0] for d in cur.description), row))
        db.executescript("""
            CREATE TABLE trip_list(trip_id PRIMARY KEY, trip_name, trip_memo, in_date,
                out_date, stayed_day, calendar_visible_yn, is_deleted);
            CREATE TABLE country_list(country_id PRIMARY KEY, country_name, country_name_ko,
                visit_count, visit_status);
            CREATE TABLE location_list(location_id PRIMARY KEY, country_id, location_name,
                location_name_ko, visit_count, visit_status);
            CREATE TABLE trip_country_score(trip_country_id PRIMARY KEY, country_score);
            CREATE TABLE trip_location_score(trip_location_id PRIMARY KEY, location_score);
            CREATE TABLE trip_country_list(trip_country_id PRIMARY KEY, trip_id, country_id,
                in_date, out_date, stayed_day);
            CREATE TABLE trip_location_list(trip_location_id PRIMARY KEY, trip_id, country_id,
                location_id, location_in, location_out, stayed_day);
            INSERT INTO trip_list VALUES (1,'First',NULL,NULL,NULL,NULL,'Y',0),
                (2,'Other',NULL,NULL,NULL,NULL,'Y',0);
            INSERT INTO country_list VALUES (3,'Korea',NULL,8,'TRIP');
            INSERT INTO location_list VALUES (4,3,'Seoul',NULL,5,'STAY');
            INSERT INTO trip_country_list VALUES (10,1,3,'2026-01-01','2026-01-05',4),
                (11,1,3,'2026-02-01','2026-02-05',4);
            INSERT INTO trip_location_list VALUES (20,1,3,4,'2026-02-02','2026-02-03',1),
                (21,1,3,4,'2026-02-04','2026-02-05',1);
            ALTER TABLE trip_location_list ADD COLUMN sort_order INTEGER;
            ALTER TABLE trip_location_list ADD COLUMN memo TEXT;
            CREATE TABLE trip_url(trip_url_id PRIMARY KEY, trip_id, title, url, platform, sort_order, created_at, updated_at);
            CREATE TABLE trip_location_url(trip_location_url_id PRIMARY KEY, trip_location_id,
                title, url, platform, visit_date, sort_order, created_at, updated_at);
        """)
        connection = patch("app.get_connection", return_value=db)
        connection.start()
        self.addCleanup(connection.stop)

    def delete(self, kind, key, trip=1):
        return self.client.post(f"/trips/{trip}/visits/delete",
                                headers={"X-Trip-Detail": "1"},
                                data={"kind": kind, "visit_id": key})

    def test_rating_warning_data_is_per_visit(self):
        self.db.execute("INSERT INTO trip_country_score VALUES (10, 8)")
        self.db.execute("INSERT INTO trip_location_score VALUES (20, 10)")
        html = self.client.get("/trips/1").text
        for key, target, score in ((10, 3, "8"), (11, 3, ""), (20, 4, "10"), (21, 4, "")):
            self.assertIn(f'data-key="{key}" data-value="{target}" data-score="{score}"', html)

    def test_city_delete_preserves_repeat_and_blocks_duplicate(self):
        self.assertEqual(self.delete("location", 20).json, {"deleted": True})
        self.assertIn("FROM trip_list WHERE trip_id = %s AND is_deleted = 0 FOR UPDATE",
                      self.db.queries[0])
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
        self.assertFalse(any(q.startswith("DELETE") for q in self.db.queries))

    def test_unassigned_city_blocks_empty_visit(self):
        self.db.execute("UPDATE trip_location_list SET location_in=NULL WHERE trip_location_id=20")
        self.db.commit()
        response = self.delete("country", 10)
        self.assertEqual(response.status_code, 409)
        self.assertIn("미확정", response.json["error"])
        self.assertIn("Seoul", response.json["error"])

    def test_single_visit_owns_missing_and_out_of_range_dates(self):
        self.db.execute("DELETE FROM trip_country_list WHERE trip_country_id=11")
        self.db.execute("UPDATE trip_location_list SET location_in=NULL WHERE trip_location_id=20")
        self.db.commit()
        html = self.client.get("/trips/1").text
        self.assertEqual(html.split("</details>")[0].count('data-open="city"'), 2)
        self.assertNotIn("방문 회차 미확정", html)
        response = self.delete("country", 10)
        self.assertEqual(response.status_code, 409)
        self.assertIn("Seoul", response.json["error"])

    def test_changed_master_country_warns_once_and_preserves_visit_ownership(self):
        self.db.executescript("""
            INSERT INTO country_list VALUES (5,'Japan',NULL,0,'WANT');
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
        self.assertEqual(self.db.execute("SELECT country_id FROM location_list").fetchone()["country_id"], 5)

    def test_pending_mismatch_is_not_rendered_twice(self):
        self.db.executescript("""
            INSERT INTO country_list VALUES (5,'Japan',NULL,0,'WANT');
            UPDATE location_list SET country_id=5 WHERE location_id=4;
            UPDATE trip_location_list SET location_in=NULL;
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
        self.db.execute("UPDATE trip_list SET is_deleted=1 WHERE trip_id=1")
        self.db.commit()
        self.assertEqual(self.delete("location", 20).status_code, 404)
        self.assertEqual(len(self.db.execute("SELECT * FROM trip_location_list").fetchall()), 2)
        self.assertEqual(len(self.db.execute("SELECT * FROM trip_country_list").fetchall()), 2)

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
        self.assertEqual(self.db.execute("SELECT visit_count, visit_status FROM country_list").fetchone(),
                         {"visit_count": 8, "visit_status": "TRIP"})
        self.assertEqual(self.db.execute("SELECT visit_count, visit_status FROM location_list").fetchone(),
                         {"visit_count": 5, "visit_status": "STAY"})

    def test_reject_ambiguous_or_unconfirmed_request(self):
        self.assertEqual(self.delete("location", "2_0").status_code, 400)
        self.assertEqual(self.delete("location", ["20", "21"]).status_code, 400)
        self.assertEqual(self.client.post("/trips/1/visits/delete",
                         data={"kind": "location", "visit_id": "20"}).status_code, 400)
        self.assertEqual(self.db.queries, [])

    def test_failed_commit_rolls_back(self):
        for error in (pymysql.err.OperationalError(1213, "lock"),
                      pymysql.err.IntegrityError(1451, "reference")):
            with patch.object(self.db, "commit", side_effect=error):
                self.assertEqual(self.delete("location", 20).status_code, 409)
            self.assertIsNotNone(self.db.execute(
                "SELECT * FROM trip_location_list WHERE trip_location_id=20").fetchone())
