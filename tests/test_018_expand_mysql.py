"""018 expansion verification, opt-in only, isolated MySQL schema."""
import os
import unittest
from pathlib import Path
from uuid import uuid4

import pymysql
from scripts.migrate_018_expand import apply_expand

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.getenv("TRAVEL_TEST_MYSQL") == "1", "opt-in isolated MySQL test")
class Test018ExpandMySQL(unittest.TestCase):
    def setUp(self):
        import config
        self.params = dict(host=config.DB_HOST, user=config.DB_USER, password=config.DB_PASSWORD,
                           connect_timeout=5, autocommit=True)
        self.schema = "travel_018_test_" + uuid4().hex
        with pymysql.connect(**self.params) as conn, conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE `{self.schema}`")
        self.addCleanup(self.drop)
        self.conn = pymysql.connect(database=self.schema, **self.params)
        self.addCleanup(self.conn.close)
        with self.conn.cursor() as cur:
            for filename in ("baseline_009.sql", "010_add_country_name_unique.sql", "011_add_trip_is_deleted_constraints.sql",
                             "012_calendar_visibility.sql", "013_visit_count_views.sql", "014_visit_scores.sql",
                             "015_city_order.sql", "016_visit_details.sql"):
                sql = (ROOT / "migrations" / filename).read_text(encoding="utf-8")
                for stmt in "\n".join(line for line in sql.splitlines() if not line.startswith("--")).split(";"):
                    if stmt.strip():
                        cur.execute(stmt)
            cur.execute("INSERT INTO country_list(country_id,country_name) VALUES(1,'A'),(2,'B')")
            cur.execute("INSERT INTO location_list(location_id,country_id,location_name) VALUES(1,1,'A city')")
            cur.execute("INSERT INTO trip_list(trip_id,trip_name) VALUES(1,'TRIP 1'),(2,'TRIP 2')")
            cur.execute("INSERT INTO trip_country_list(trip_country_id,trip_id,country_id) VALUES(1,1,1),(2,2,1),(3,1,2)")
            cur.execute("INSERT INTO trip_location_list(trip_location_id,trip_id,country_id,location_id,memo) VALUES(1,1,1,1,'keep')")

    def drop(self):
        with pymysql.connect(**self.params) as conn, conn.cursor() as cur:
            cur.execute(f"DROP DATABASE `{self.schema}`")

    def test_interrupted_prepare_and_review_lifecycle(self):
        from unittest.mock import patch
        from app import app
        from scripts.migrate_018 import gate
        from scripts.migrate_018_data import migrate_data, backfill_city_parents, create_views
        from scripts.migrate_018_expand import create_review_tables

        with self.conn.cursor() as cur:
            cur.execute("UPDATE trip_list SET in_date='2015-01-01',out_date='9999-12-31' WHERE trip_id=1")
            cur.execute("UPDATE trip_list SET in_date='2024-05-01',out_date='2024-05-03' WHERE trip_id=2")
            cur.execute("UPDATE trip_country_list SET in_date='2024-05-01',out_date='2024-05-03'")
            apply_expand(cur)
            with self.assertRaises(RuntimeError):
                migrate_data(self.conn, life_trip_ids=[2])
            cur.execute("SELECT COUNT(*) FROM trip_list WHERE trip_type IS NOT NULL")
            self.assertEqual(cur.fetchone()[0], 0)
            apply_expand(cur)
            migrate_data(self.conn, life_trip_ids=[1], work_trip_ids=[2])
            backfill_city_parents(self.conn)
            create_review_tables(cur)
            create_views(cur)
            cur.execute("UPDATE trip_location_list SET trip_country_id=NULL,visit_purpose='TRIP'")
            cur.execute("SELECT purpose FROM trip_location_purpose_view")
            self.assertEqual(cur.fetchone()[0], "TRIP")
            cur.execute("UPDATE trip_location_list SET visit_purpose=NULL")
            cur.execute("SELECT purpose FROM trip_location_purpose_view")
            self.assertEqual(cur.fetchone()[0], "LIFE")

        def connect():
            return pymysql.connect(database=self.schema, **{**self.params, "autocommit": False})

        with patch.dict(app.config, TRAVEL_018_ENABLED=True), patch("app.get_connection", connect):
            client = app.test_client()
            self.assertFalse(gate(self.conn)["cutover_allowed"])
            self.assertIn("∞", client.get("/dashboard").text)
            for state in ("confirmed_duplicate", "confirmed_independent", "clear", "confirmed_duplicate"):
                response = client.post("/dashboard/reviews", data=dict(
                    kind="country", life_visit_id=1, ordinary_visit_id=2, state=state))
                self.assertEqual(response.status_code, 303)
                self.assertEqual(gate(self.conn)["cutover_allowed"], state != "clear")
            response = client.post("/trips/1/edit", data=dict(
                trip_type="TRIP", trip_name="Changed", in_date="2015-01-01", out_date="2024-05-03",
                calendar_visible_yn="Y"))
            self.assertEqual(response.status_code, 302)
            with self.conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM trip_country_review")
                self.assertEqual(cur.fetchone()[0], 0)
                cur.execute("SELECT visit_count FROM country_visit_count_view WHERE country_id=1")
                self.assertEqual(cur.fetchone()[0], 2)
            self.assertNotIn("∞", client.get("/dashboard").text)

    def test_nullable_link_immutable_trip_country_and_rerun(self):
        with self.conn.cursor() as cur:
            apply_expand(cur)
            apply_expand(cur)
            cur.execute("SELECT trip_country_id,memo FROM trip_location_list WHERE trip_location_id=1")
            self.assertEqual(cur.fetchone(), (None, "keep"))
            for ident in (2, 3):
                with self.assertRaises(pymysql.err.IntegrityError):
                    cur.execute("UPDATE trip_location_list SET trip_country_id=%s WHERE trip_location_id=1", (ident,))
            cur.execute("UPDATE trip_location_list SET trip_country_id=1 WHERE trip_location_id=1")
            cur.execute("SELECT trip_country_id FROM trip_location_list WHERE trip_location_id=1")
            self.assertEqual(cur.fetchone(), (1,))
            with self.assertRaises(pymysql.err.IntegrityError):
                cur.execute("DELETE FROM trip_country_list WHERE trip_country_id=1")
            cur.execute("UPDATE trip_location_list SET trip_country_id=NULL WHERE trip_location_id=1")
            cur.execute("DELETE FROM trip_country_list WHERE trip_country_id=1")
            cur.execute("UPDATE country_list SET map_code='KOR' WHERE country_id=1")
            with self.assertRaises(pymysql.err.IntegrityError):
                cur.execute("UPDATE country_list SET map_code='KOR' WHERE country_id=2")

    def test_review_fk_cascade_and_same_destination(self):
        from scripts.migrate_018_expand import create_review_tables
        with self.conn.cursor() as cur:
            apply_expand(cur)
            create_review_tables(cur)
            create_review_tables(cur)
            with self.assertRaises(pymysql.err.IntegrityError):
                cur.execute("INSERT INTO trip_country_review(life_visit_id,ordinary_visit_id,life_trip_id,ordinary_trip_id,country_id) VALUES(1,3,1,1,1)")
            cur.execute("INSERT INTO trip_country_review(life_visit_id,ordinary_visit_id,life_trip_id,ordinary_trip_id,country_id) VALUES(1,2,1,2,1)")
            cur.execute("DELETE FROM trip_country_list WHERE trip_country_id=2")
            cur.execute("SELECT COUNT(*) FROM trip_country_review")
            self.assertEqual(cur.fetchone(), (0,))

    def test_data_backfill_views_and_life_reversion(self):
        from scripts.migrate_018_data import migrate_data, backfill_city_parents, create_views
        from scripts.migrate_018_expand import create_review_tables
        with self.conn.cursor() as cur:
            cur.execute("UPDATE trip_list SET in_date='2015-01-01',out_date='9999-12-31' WHERE trip_id=1")
            cur.execute("UPDATE country_list SET visit_status='STAY' WHERE country_id=1")
            cur.execute("UPDATE location_list SET visit_status='WANT' WHERE location_id=1")
            apply_expand(cur)
        self.assertEqual(migrate_data(self.conn,life_trip_ids=[1],work_trip_ids=[2])["life"],1)
        self.assertTrue(migrate_data(self.conn,life_trip_ids=[1],work_trip_ids=[2])["already_applied"])
        self.assertEqual(backfill_city_parents(self.conn)["counts"],{"unique":1})
        self.assertEqual(backfill_city_parents(self.conn)["counts"],{"already_linked":1})
        with self.conn.cursor() as cur:
            create_review_tables(cur)
            create_views(cur)
            cur.execute("SELECT trip_type,out_date FROM trip_list WHERE trip_id=1")
            self.assertEqual(cur.fetchone(),("LIFE",None))
            cur.execute("SELECT representative_status,actual_visit_count,unlimited_visit_yn FROM country_visit_count_view WHERE country_id=1")
            self.assertEqual(cur.fetchone(),("LIFE",2,"Y"))
            cur.execute("SELECT pick_yn FROM location_list WHERE location_id=1")
            self.assertEqual(cur.fetchone(),("Y",))
            cur.execute("UPDATE trip_country_list SET visit_purpose='TRIP' WHERE trip_country_id=1")
            cur.execute("SELECT purpose FROM trip_location_purpose_view WHERE trip_location_id=1")
            self.assertEqual(cur.fetchone(),("TRIP",))
            cur.execute("UPDATE trip_location_list SET trip_country_id=NULL WHERE trip_location_id=1")
            cur.execute("SELECT purpose FROM trip_location_purpose_view WHERE trip_location_id=1")
            self.assertEqual(cur.fetchone(),("LIFE",))
            cur.execute("UPDATE trip_list SET trip_type='TRIP' WHERE trip_id=1")
            cur.execute("SELECT representative_status,actual_visit_count,unlimited_visit_yn FROM country_visit_count_view WHERE country_id=1")
            self.assertEqual(cur.fetchone(),("WORK",2,"N"))
