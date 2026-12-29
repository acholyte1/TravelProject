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

    def prepare_review_fixture(self):
        """A real 018 DB, not 017 fixtures with only the flag changed."""
        from scripts.migrate_018_data import migrate_data, backfill_city_parents, create_views
        from scripts.migrate_018_expand import create_review_tables
        with self.conn.cursor() as cur:
            cur.execute("UPDATE trip_list SET in_date='2015-01-01',out_date='9999-12-31' WHERE trip_id=1")
            cur.execute("UPDATE trip_list SET in_date='2024-05-01',out_date='2024-05-03' WHERE trip_id=2")
            cur.execute("UPDATE trip_country_list SET in_date='2024-04-28',out_date='2024-05-03' WHERE trip_country_id=1")
            cur.execute("UPDATE trip_country_list SET in_date='2024-05-01',out_date='2024-05-03' WHERE trip_country_id=2")
            apply_expand(cur)
        migrate_data(self.conn,life_trip_ids=[1],work_trip_ids=[2])
        backfill_city_parents(self.conn)
        with self.conn.cursor() as cur:
            create_review_tables(cur)
            create_views(cur)

    def route_connection(self):
        return pymysql.connect(database=self.schema, **{**self.params,"autocommit":False})

    def test_review_only_and_migrated_db_guard(self):
        from unittest.mock import patch
        import db
        from app import app
        from scripts.migrate_018 import gate
        self.prepare_review_fixture()
        with self.subTest(scenario="legacyGuard"):
            with patch.dict(os.environ,TRAVEL_018_ENABLED="0",TRAVEL_018_REVIEW_ONLY="0"), patch.object(db,"DB_NAME",self.schema):
                with self.assertRaises(db.MigratedDatabaseError):
                    db.get_connection()
        with self.subTest(scenario="reviewGate"):
            with patch.dict(app.config,TRAVEL_018_ENABLED=False,TRAVEL_018_REVIEW_ONLY=True), patch("app.get_connection",self.route_connection):
                client=app.test_client()
                self.assertFalse(gate(self.conn)["cutover_allowed"])
                self.assertEqual(client.get("/dashboard/reviews").status_code,200)
                self.assertEqual(client.get("/dashboard").status_code,503)
                self.assertEqual(client.post("/countries/1/edit",data={"visit_status":"WANT"}).status_code,503)
                self.assertEqual(client.post("/dashboard/reviews",data=dict(kind="country",life_visit_id=1,
                     ordinary_visit_id=2,state="confirmed_duplicate")).status_code,303)
                self.assertTrue(gate(self.conn)["cutover_allowed"])

    def test_legacy_unlimited_loss_is_explicit_block_or_ack(self):
        from scripts.migrate_018 import gate
        self.prepare_review_fixture()
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO location_list(location_id,country_id,location_name,unlimited_visit_yn,visit_count) VALUES(2,1,'Legacy infinite','Y',NULL)")
            cur.execute("INSERT INTO trip_location_list(trip_id,country_id,location_id,visit_purpose) VALUES(2,1,2,'TRIP')")
            cur.execute("INSERT INTO trip_country_review(life_visit_id,ordinary_visit_id,life_trip_id,ordinary_trip_id,country_id,state) VALUES(1,2,1,2,1,'confirmed_independent')")
        result=gate(self.conn)
        self.assertFalse(result["cutover_allowed"])
        self.assertTrue(any(x.get("legacy_unlimited_without_life",{}).get("key")=="location:2" for x in result["block"] if isinstance(x,dict)))
        result=gate(self.conn,legacy_ack={"location:2"})
        self.assertTrue(result["cutover_allowed"])
        self.assertTrue(any(x.get("acknowledged") for x in result["warn"] if isinstance(x,dict)))

    def test_m2_disjoint_date_edit_requires_reconsideration_and_rollback(self):
        from unittest.mock import patch
        from app import app
        self.prepare_review_fixture()
        data=dict(action="edit",trip_country_id="2",country_id="1",in_date="2033-05-01",out_date="2033-05-03")
        with patch.dict(app.config,TRAVEL_018_ENABLED=True), patch("app.get_connection",self.route_connection):
            client=app.test_client()
            review=dict(kind="country",life_visit_id=1,ordinary_visit_id=2,state="confirmed_duplicate")
            self.assertEqual(client.post("/dashboard/reviews",data=review).status_code,303)
            response=client.post("/trips/2",data=data,headers={"X-Trip-Detail":"1"})
            self.assertEqual(response.status_code,409)
            self.assertFalse(response.json["review_candidates"][0]["can_duplicate"])
            with self.conn.cursor() as cur:
                cur.execute("SELECT in_date FROM trip_country_list WHERE trip_country_id=2")
                self.assertEqual(str(cur.fetchone()[0]),"2024-05-01")
                cur.execute("SELECT state FROM trip_country_review")
                self.assertEqual(cur.fetchone()[0],"confirmed_duplicate")
            data["review_choices"]='{"1":"confirmed_independent"}'
            response=client.post("/trips/2",data=data,headers={"X-Trip-Detail":"1"})
            self.assertEqual(response.status_code,200)
            self.assertEqual(client.post("/dashboard/reviews",data=review).status_code,422)
            with self.conn.cursor() as cur:
                cur.execute("SELECT state FROM trip_country_review")
                self.assertEqual(cur.fetchone()[0],"confirmed_independent")

    def test_m3_trip_type_change_confirmation_and_retry(self):
        from unittest.mock import patch
        from app import app
        self.prepare_review_fixture()
        with patch.dict(app.config,TRAVEL_018_ENABLED=True), patch("app.get_connection",self.route_connection):
            client=app.test_client()
            fields=dict(trip_name="Changed",trip_type="TRIP",in_date="2015-01-01",out_date="2024-05-03",calendar_visible_yn="Y")
            self.assertEqual(client.post("/trips/1/edit",data=fields).status_code,302)
            fields["trip_type"]="LIFE"
            fields["out_date"]=""
            response=client.post("/trips/1/edit?modal=edit",data=fields)
            self.assertEqual(response.status_code,409)
            self.assertTrue(response.json["review_candidates"])
            with self.conn.cursor() as cur:
                cur.execute("SELECT trip_type FROM trip_list WHERE trip_id=1")
                self.assertEqual(cur.fetchone()[0],"TRIP")
            fields["review_choices"]='{"country:1:2":"confirmed_duplicate"}'
            response=client.post("/trips/1/edit?modal=edit",data=fields)
            self.assertEqual(response.status_code,303)
            with self.conn.cursor() as cur:
                cur.execute("SELECT trip_type FROM trip_list WHERE trip_id=1")
                self.assertEqual(cur.fetchone()[0],"LIFE")
                cur.execute("SELECT state FROM trip_country_review")
                self.assertEqual(cur.fetchone()[0],"confirmed_duplicate")

    def test_018_crud_auto_parent_pick_and_rating(self):
        from unittest.mock import patch
        from app import app
        self.prepare_review_fixture()
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO location_list(location_id,country_id,location_name) VALUES(2,1,'New city')")
        with patch.dict(app.config,TRAVEL_018_ENABLED=True), patch("app.get_connection",self.route_connection):
            client=app.test_client()
            page=client.get("/trips/2/countries/1/locations")
            self.assertIn('value="auto"',page.text)
            fields=dict(action="add",location_id=2,location_in="2024-05-01",location_out="2024-05-03",
                        trip_country_id="auto",visit_purpose="WORK")
            response=client.post("/trips/2/countries/1/locations",data=fields)
            self.assertEqual(response.status_code,302)
            with self.conn.cursor() as cur:
                cur.execute("SELECT trip_location_id,trip_country_id FROM trip_location_list WHERE trip_id=2 AND location_id=2")
                ident,parent=cur.fetchone()
                self.assertEqual(parent,2)
            self.assertEqual(client.post(f"/trips/2/visits/location/{ident}/score",
                                  data=dict(action="save",target_id=2,score=8)).status_code,303)
            # Legacy physical flags are not writable through 018.
            bad=client.post("/locations/2/edit",data=dict(country_id=1,location_name="New city",unlimited_visit_yn="Y"))
            self.assertEqual(bad.status_code,200)
            self.assertIn("018 방문 상태는 실제 방문 기록에서 자동 집계됩니다.",bad.text)
            with self.conn.cursor() as cur:
                cur.execute("SELECT unlimited_visit_yn FROM location_list WHERE location_id=2")
                self.assertEqual(cur.fetchone()[0],"N")
            response=client.post("/locations/2/edit",data=dict(country_id=1,location_name="New city",pick_yn="Y"))
            self.assertEqual(response.status_code,302)
            with self.conn.cursor() as cur:
                cur.execute("SELECT pick_yn FROM location_list WHERE location_id=2")
                self.assertEqual(cur.fetchone()[0],"Y")
                cur.execute("SELECT representative_status,actual_visit_count FROM location_visit_summary_view WHERE location_id=2")
                self.assertEqual(cur.fetchone(),("WORK",1))
            self.assertEqual(client.get("/dashboard?year=2024").status_code,200)

    def test_l1_different_trips_check_periods_concurrently_018(self):
        from unittest.mock import patch
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from app import app, has_visit_period_conflict
        self.prepare_review_fixture()
        for index,(kind,edit) in enumerate((("country",False),("country",True),("location",False),("location",True)),10):
            with self.subTest(kind=kind,edit=edit), self.conn.cursor() as cur:
                cur.execute("INSERT INTO country_list(country_id,country_name) VALUES(%s,%s)",(index,f"C{index}"))
                cur.execute("INSERT INTO location_list(location_id,country_id,location_name) VALUES(%s,%s,%s)",(index,index,f"L{index}"))
                country_end = "2025-02-28" if kind == "location" else "2025-01-02"
                ids={}
                for trip_id in (1,2):
                    if kind=="location" or edit:
                        cur.execute(
                            "INSERT INTO trip_country_list(trip_id,country_id,in_date,out_date,visit_purpose) "
                            "VALUES(%s,%s,'2025-01-01',%s,'TRIP')",
                            (trip_id, index, country_end),
                        )
                        ids[trip_id]=cur.lastrowid
                    if kind=="location" and edit:
                        cur.execute("INSERT INTO trip_location_list(trip_id,country_id,location_id,trip_country_id,location_in,location_out,visit_purpose) VALUES(%s,%s,%s,%s,'2025-01-01','2025-01-02','TRIP')",(trip_id,index,index,ids[trip_id]))
                        ids[trip_id]=cur.lastrowid
                barrier=Barrier(2,timeout=8)
                # Both transactions must reach their local period check. The
                # final same-destination review lock may briefly serialize.
                def watched(*args,**kwargs):
                    value=has_visit_period_conflict(*args,**kwargs)
                    barrier.wait()
                    return value
                with patch.dict(app.config,TRAVEL_018_ENABLED=True), patch("app.get_connection",self.route_connection), patch("app.has_visit_period_conflict",side_effect=watched):
                    def post(trip_id):
                        form=dict(action="edit" if edit else "add",visit_purpose="TRIP")
                        if kind=="country":
                            path=f"/trips/{trip_id}"
                            form.update(country_id=index,in_date="2025-02-01",out_date="2025-02-02")
                        else:
                            path=f"/trips/{trip_id}/countries/{index}/locations"
                            form.update(location_id=index,location_in="2025-02-01",location_out="2025-02-02")
                        if edit: form[f"trip_{kind}_id"]=ids[trip_id]
                        return app.test_client().post(path,data=form).status_code
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        a=pool.submit(post,1); b=pool.submit(post,2)
                        self.assertEqual((a.result(timeout=15),b.result(timeout=15)),(302,302))

    def test_018_regression_memo_urls_order_calendar_and_pick_score(self):
        """Existing 014–016 functionality checked with 018 views and routes."""
        import json
        from unittest.mock import patch
        from app import app, load_timeline, group_trip_cities, timeline_order
        self.prepare_review_fixture()
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO location_list(location_id,country_id,location_name) VALUES(2,1,'Second city'),(3,1,'Wanted city')")
            cur.execute("INSERT INTO trip_location_list(trip_id,country_id,location_id,trip_country_id,location_in,location_out,visit_purpose,sort_order) VALUES(2,1,2,2,'2024-05-01','2024-05-03','WORK',1)")
            first=cur.lastrowid
            cur.execute("INSERT INTO trip_location_list(trip_id,country_id,location_id,trip_country_id,location_in,location_out,visit_purpose,sort_order) VALUES(2,1,1,2,'2024-05-01','2024-05-03','WORK',2)")
            second=cur.lastrowid
            cur.execute("INSERT INTO trip_location_list(trip_id,country_id,location_id,trip_country_id,visit_purpose) VALUES(2,1,3,2,'PICK')")
            wanted=cur.lastrowid
            # This pair is deliberately independent; no unrelated save prompt.
            cur.execute("INSERT INTO trip_location_review(life_visit_id,ordinary_visit_id,life_trip_id,ordinary_trip_id,country_id,location_id,state) VALUES(1,%s,1,2,1,1,'confirmed_independent')",(second,))
        with patch.dict(app.config,TRAVEL_018_ENABLED=True), patch("app.get_connection",self.route_connection):
            client=app.test_client()
            page=client.get("/trips/2")
            self.assertEqual(page.status_code,200)
            from re import search
            token=search(rf'data-key="{first}" data-value="2" data-score=""\s+data-version="(\w+)"',page.text)[1]
            fields=dict(action="edit",trip_location_id=first,location_id=2,location_in="2024-05-01",location_out="2024-05-03",
                        trip_country_id=2,visit_purpose="WORK",visit_version=token,memo="018 preserved",
                        urls=json.dumps([dict(title="Link",url="https://example.org/018",visit_date="2024-05-02")]))
            res=client.post("/trips/2/countries/1/locations",data=fields,headers={"X-Trip-Detail":"1"})
            self.assertEqual(res.status_code,200,res.text)
            with self.conn.cursor(pymysql.cursors.DictCursor) as cur:
                visits,cities=load_timeline(cur,2)
                pending=group_trip_cities(visits,cities)
                version,groups=timeline_order(visits,cities,pending)
            self.assertIn([first,second],groups)
            newgroups=[list(reversed(g)) if g==[first,second] else g for g in groups]
            self.assertEqual(client.post("/trips/2/city-order",json=dict(version=version,groups=newgroups)).status_code,200)
            self.assertEqual(client.post(f"/trips/2/visits/location/{wanted}/score",data=dict(action="save",target_id=3,score=8)).status_code,422)
            self.assertEqual(client.post(f"/trips/2/visits/location/{first}/score",data=dict(action="save",target_id=2,score=8)).status_code,303)
            with self.conn.cursor() as cur:
                cur.execute("SELECT sort_order,memo FROM trip_location_list WHERE trip_location_id=%s",(first,))
                self.assertEqual(cur.fetchone(),(2,"018 preserved"))
                cur.execute("SELECT url,visit_date FROM trip_location_url WHERE trip_location_id=%s",(first,))
                url,visit_day=cur.fetchone()
                self.assertEqual((url,str(visit_day)),("https://example.org/018","2024-05-02"))
                cur.execute("SELECT location_score FROM trip_location_score WHERE trip_location_id=%s",(first,))
                self.assertEqual(cur.fetchone()[0],8)
                cur.execute("SELECT actual_visit_count FROM location_visit_summary_view WHERE location_id=3")
                self.assertEqual(cur.fetchone()[0],0)
                cur.execute("UPDATE trip_list SET calendar_visible_yn='N' WHERE trip_id=2")
            options=client.get("/api/travel/options?scope=calendar").json
            self.assertNotIn(2,{t["id"] for t in options["trip"]})

    def test_h1_gate_blocks_open_and_undated_life_on_real_mysql(self):
        from scripts.migrate_018 import gate
        self.prepare_review_fixture()
        for start in ("2015-01-01",None):
            with self.subTest(start=start), self.conn.cursor() as cur:
                cur.execute("UPDATE trip_country_list SET in_date=%s,out_date=NULL WHERE trip_country_id=1",(start,))
                result=gate(self.conn)
                self.assertFalse(result["cutover_allowed"])
                self.assertTrue(any(row.get("unreviewed",{}).get("life_id")==1 for row in result["block"] if isinstance(row,dict)))

    def test_l1_same_destination_concurrent_life_and_work_cannot_skip_review(self):
        from unittest.mock import patch
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from app import app, has_visit_period_conflict
        self.prepare_review_fixture()
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO country_list(country_id,country_name) VALUES(10,'Race destination')")
        barrier=Barrier(2,timeout=8)
        def watched(*args,**kwargs):
            value=has_visit_period_conflict(*args,**kwargs)
            barrier.wait()
            return value
        def fields():
            return dict(action="add",country_id=10,in_date="2024-05-01",out_date="2024-05-03")
        with patch.dict(app.config,TRAVEL_018_ENABLED=True), patch("app.get_connection",self.route_connection):
            with patch("app.has_visit_period_conflict",side_effect=watched):
                def save(tid):
                    return app.test_client().post(f"/trips/{tid}",data=fields(),headers={"X-Trip-Detail":"1"})
                with ThreadPoolExecutor(max_workers=2) as pool:
                    one=pool.submit(save,1);two=pool.submit(save,2)
                    responses=[one.result(timeout=15),two.result(timeout=15)]
            self.assertEqual(sorted(r.status_code for r in responses),[200,409])
            failed=next(i for i,r in enumerate(responses,1) if r.status_code==409)
            pending=responses[failed-1].json["review_candidates"][0]
            with self.conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM trip_country_list WHERE country_id=10")
                self.assertEqual(cur.fetchone()[0],1)
            import json
            payload=fields()|dict(review_choices=json.dumps({pending["other_id"]:"confirmed_duplicate"}))
            saved=app.test_client().post(f"/trips/{failed}",data=payload,headers={"X-Trip-Detail":"1"})
            self.assertEqual(saved.status_code,200,saved.text)
            with self.conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM trip_country_list WHERE country_id=10")
                self.assertEqual(cur.fetchone()[0],2)
                cur.execute("SELECT state FROM trip_country_review WHERE country_id=10")
                self.assertEqual(cur.fetchone()[0],"confirmed_duplicate")

    def test_n2_confirmed_open_life_without_common_observed_year_is_noop(self):
        from unittest.mock import patch
        from app import app
        from dashboard_018 import load_dashboard, build_dashboard
        from review_018 import prepare_reviews
        from scripts.migrate_018 import gate
        self.prepare_review_fixture()
        with self.conn.cursor() as cur:
            cur.execute("DELETE FROM trip_country_list WHERE trip_country_id=3")
            cur.execute("UPDATE trip_country_list SET in_date='2015-01-01',out_date=NULL WHERE trip_country_id=1")
            cur.execute("UPDATE trip_location_list SET location_in='2015-01-01',location_out=NULL WHERE trip_location_id=1")
            cur.execute("""INSERT INTO trip_location_list(trip_location_id,trip_id,country_id,location_id,trip_country_id,location_in,location_out)
                           VALUES(2,2,1,1,2,'2024-05-01','2024-05-03')""")
        with self.conn.cursor(pymysql.cursors.DictCursor) as cur:
            before=load_dashboard(cur)
        before_stats=build_dashboard(before,{})
        self.assertFalse(gate(self.conn)["cutover_allowed"])
        with patch.dict(app.config,TRAVEL_018_ENABLED=False,TRAVEL_018_REVIEW_ONLY=True), patch("app.get_connection",self.route_connection):
            client=app.test_client()
            page=client.get("/dashboard/reviews")
            self.assertEqual(page.status_code,200)
            self.assertIn("공통 관측 연도 없음",page.text)
            for kind in ("country","location"):
                response=client.post("/dashboard/reviews",data=dict(kind=kind,life_visit_id=1,
                                     ordinary_visit_id=2,state="confirmed_duplicate"))
                self.assertEqual(response.status_code,303)
            page=client.get("/dashboard/reviews")
            self.assertIn("집계 수치 변경 없음",page.text)
        self.assertTrue(gate(self.conn)["cutover_allowed"])
        with self.conn.cursor(pymysql.cursors.DictCursor) as cur:
            after=load_dashboard(cur)
        _,_,candidates=prepare_reviews(after)
        self.assertEqual(len(candidates),2)
        self.assertTrue(all(c["state"]=="confirmed_duplicate" and c["duplicate_years"]==() for c in candidates))
        final=build_dashboard(after,{})
        self.assertEqual(final["years"],before_stats["years"])
        self.assertEqual(final["revisits"],before_stats["revisits"])
        self.assertEqual(final["all_unreviewed_count"],0)
        for prefix in ("country","city"):
            self.assertEqual(final["revisits"][prefix]["rate"],100)
            self.assertEqual(build_dashboard(after,{"year":2015})["years"][0]["valid_"+prefix+"_visits"],1)
            self.assertEqual(build_dashboard(after,{"year":2024})["years"][0]["valid_"+prefix+"_visits"],1)
        self.assertNotIn(2016,final["year_options"])
