"""018: independent literal fixtures for SQL, pure Python and DB-backed dashboard."""
from copy import deepcopy
from datetime import date

import pymysql

from dashboard_018 import build_dashboard, load_dashboard
from purpose_018 import effective_purpose


class MetricCoverage:
    def sql(self, statement, args=None):
        with self.connect(self.schema, autocommit=True) as db, db.cursor() as cur:
            cur.execute(statement, args)
            return list(cur.fetchall())

    def sources(self, trips, countries, cities, *, pick="N", legacy=None):
        # Inputs are authored separately from the rows loaded by the application.
        with self.connect(self.schema) as db, db.cursor(pymysql.cursors.DictCursor) as cur:
            actual = load_dashboard(cur)
        master = dict(id=1, region_id=None, legacy_status=None, pick_yn="N")
        manual = dict(regions=[], countries=[dict(master, en="A", name="A", map_code=None)],
                      cities=[dict(master, country_id=1, name="X")], trips=[],
                      country_visits=[], city_visits=[], country_reviews=[], city_reviews=[])
        manual["cities"][0].update(pick_yn=pick, legacy_status=legacy)
        for tid, start, end, purpose, visible in trips:
            manual["trips"].append(dict(id=tid, name=str(tid), start=date.fromisoformat(start),
                                        end=date.fromisoformat(end), trip_type=purpose, visible=visible))
        for table, rows in (("country_visits", countries), ("city_visits", cities)):
            for vid, tid, day, purpose in rows:
                manual[table].append(dict(visit_id=vid, trip_id=tid, id=1, country_id=1,
                                          start=date.fromisoformat(day), end=date.fromisoformat(day),
                                          score=None, memo=None, has_link=False, purpose=purpose))
            self.assertCountEqual([(r["visit_id"], r["trip_id"], r["purpose"]) for r in actual[table]],
                                  [(v, t, p) for v, t, _, p in rows])
        return manual, actual

    def seed_metrics(self, trips, countries, cities):
        self.sql("DELETE FROM trip_list")
        for tid, start, end, kind, visible in trips:
            self.sql("""INSERT INTO trip_list(trip_id,trip_name,in_date,out_date,trip_type,calendar_visible_yn)
                        VALUES(%s,%s,%s,%s,%s,%s)""", (tid, str(tid), start, end, kind, visible))
        for vid, tid, day, _ in countries:
            self.sql("""INSERT INTO trip_country_list(trip_country_id,trip_id,country_id,in_date,out_date)
                        VALUES(%s,%s,1,%s,%s)""", (vid, tid, day, day))
        for vid, tid, day, _ in cities:
            self.sql("""INSERT INTO trip_location_list(trip_location_id,trip_id,country_id,location_id,
                        location_in,location_out) VALUES(%s,%s,1,1,%s,%s)""", (vid, tid, day, day))

    def summaries(self, status, count, display, flag):
        for kind in ("country", "location"):
            self.assertEqual(self.sql(f"SELECT {kind}_id,representative_status,actual_visit_count "
                                      f"FROM {kind}_visit_summary_view"), [(1, status, count)])
            self.assertEqual(self.sql(f"SELECT {kind}_id,representative_status,actual_visit_count,"
                                      f"visit_count,unlimited_visit_yn FROM {kind}_visit_count_view"),
                             [(1, status, count, display, flag)])

    def metrics(self, sources, filters, status, count, events, *, new=None, annual=None):
        for source in sources:
            result = build_dashboard(deepcopy(source), filters)
            for kind, n in zip(("country", "city"), events):
                plural = "countries" if kind == "country" else "cities"
                if status:
                    self.assertEqual([(s["code"], s[plural]) for s in result["status_counts"] if s[plural]],
                                     [(status, 1)])
                self.assertEqual(result[kind + "_count"], int(count > 0))
                rank = result["rankings"][kind]
                rows = rank["finite"] + rank["unlimited"]
                self.assertEqual([(r["id"], r["count"], r["revisit_events"]) for r in rows],
                                 [(1, count, n)] if count else [])
                rv = result["revisits"][kind]
                self.assertEqual((rv["count"], rv["total"]), (int(n >= 2), int(n > 0)))
                if n:
                    self.assertEqual(rv["rate"], 100 if n >= 2 else 0)
                if new is not None:
                    self.assertEqual(sum(y["new_" + plural] for y in result["years"]), new)
                if annual is not None:
                    self.assertEqual([(y["year"], y["new_" + plural], y["valid_" + kind + "_visits"])
                                      for y in result["years"]], annual)

    def test_purpose_lineage(self):
        trips = [(1, "2024-01-01", "2024-01-31", "TRIP", "Y")]
        self.seed_metrics(trips, [], [])
        self.sql("""INSERT INTO trip_country_list(trip_country_id,trip_id,country_id,in_date,out_date,visit_purpose)
                    VALUES(1,1,1,'2024-01-01','2024-01-10','WORK'),(2,1,1,'2024-01-20','2024-01-31',NULL)""")
        links = [(1, None), (1, "LIFE"), (2, None), (None, None), (1, "PICK")]
        days = ["2024-01-02", "2024-01-03", "2024-01-21", "2024-01-04", "2024-01-05"]
        for i, (parent, value) in enumerate(links, 1):
            self.sql("""INSERT INTO trip_location_list(trip_location_id,trip_id,country_id,location_id,
                        trip_country_id,visit_purpose,location_in,location_out) VALUES(%s,1,1,1,%s,%s,%s,%s)""",
                     (i, parent, value, days[i-1], days[i-1]))
        for scenario, first in (("original", "WORK"), ("parent_changed", "TRIP")):
            with self.subTest(scenario=scenario):
                if scenario == "parent_changed":
                    self.sql("UPDATE trip_country_list SET visit_purpose='TRIP' WHERE trip_country_id=1")
                expected = [first, "LIFE", "TRIP", "TRIP", "PICK"]
                self.assertEqual(self.sql("SELECT trip_country_id,visit_purpose FROM trip_location_list ORDER BY trip_location_id"), links)
                self.assertEqual([effective_purpose("TRIP", v, first if p == 1 else None) for p,v in links], expected)
                self.assertEqual([effective_purpose("TRIP", v) for v in (first, None)], [first, "TRIP"])
                self.assertEqual(self.sql("SELECT trip_country_id,purpose FROM trip_country_purpose_view ORDER BY 1"),
                                 [(1, first), (2, "TRIP")])
                self.assertEqual(self.sql("SELECT trip_location_id,purpose FROM trip_location_purpose_view ORDER BY 1"),
                                 list(enumerate(expected, 1)))
                self.assertCountEqual(self.sql("SELECT purpose FROM country_visit_purpose_union_view"),
                                      [(p,) for p in [first, "TRIP"] + expected])
                self.assertEqual(self.sql("SELECT trip_type FROM trip_list"), [("TRIP",)])
                for src in self.sources(trips, [(1,1,"2024-01-01",first),(2,1,"2024-01-20","TRIP")],
                                        [(i,1,days[i-1],p) for i,p in enumerate(expected,1)]):
                    self.assertEqual(build_dashboard(src, {})["trip_count"], 1)

    def test_status_ladder(self):
        self.sql("UPDATE location_list SET pick_yn='Y'")
        trips, cities = [], []
        self.seed_metrics([], [], [])
        for scenario, status, count, display, flag in [
            ("child_pick","PICK",0,0,"N"), ("add_pick","PICK",0,0,"N"),
            ("add_trip","TRIP",1,1,"N"), ("add_work","WORK",2,2,"N"), ("add_life","LIFE",3,None,"Y"),
            ("remove_life","WORK",2,2,"N"), ("remove_work","TRIP",1,1,"N"),
            ("remove_trip","PICK",0,0,"N"), ("remove_pick","PICK",0,0,"N"), ("legacy_work","WORK",0,0,"N")]:
            with self.subTest(scenario=scenario):
                if scenario.startswith("add_"):
                    i = len(trips)+1
                    day = f"2024-0{i}-01"
                    purpose = scenario.removeprefix("add_").upper()
                    trips.append((i,day,day,purpose,"Y"))
                    cities.append((i,i,day,purpose))
                    self.sql("""INSERT INTO trip_list(trip_id,trip_name,in_date,out_date,trip_type)
                                VALUES(%s,'T',%s,%s,%s)""", (i,day,day,purpose))
                    self.sql("""INSERT INTO trip_location_list(trip_location_id,trip_id,country_id,location_id,
                                location_in,location_out) VALUES(%s,%s,1,1,%s,%s)""", (i,i,day,day))
                elif scenario.startswith("remove_"):
                    self.sql("UPDATE trip_list SET is_deleted=1 WHERE trip_id=%s", (trips.pop()[0],))
                    cities.pop()
                self.assertEqual(self.sql("SELECT pick_yn FROM location_list"), [("Y",)])
                if scenario == "legacy_work":
                    self.sql("UPDATE location_list SET visit_status='WORK'")
                    self.assertEqual(self.sql("SELECT representative_status,actual_visit_count FROM location_visit_summary_view"), [("WORK",0)])
                    for src in self.sources([], [], [], pick="Y", legacy="WORK"):
                        stats = build_dashboard(src, {})
                        self.assertEqual([x["code"] for x in stats["status_counts"] if x["cities"]], ["WORK"])
                        self.assertEqual(stats["city_count"], 0)
                else:
                    self.summaries(status,count,display,flag)
                    self.metrics(self.sources(trips, [], cities, pick="Y"), {}, status, count, (count,count))

    def test_event_units(self):
        trips = [(1,"2024-01-01","2024-01-05","TRIP","Y"),(2,"2024-03-01","2024-03-05","LIFE","Y")]
        countries = [(1,1,"2024-01-01","TRIP"), (2,1,"2024-01-04","TRIP")]
        cities = countries + [(3,2,"2024-03-01","LIFE"),(4,2,"2024-03-04","LIFE")]
        self.seed_metrics(trips,countries,cities)
        src = self.sources(trips,countries,cities)
        with self.subTest(scenario="all_trips"):
            self.summaries("LIFE",2,None,"Y")
            self.metrics(src,{}, "LIFE",2,(2,3))
        with self.subTest(scenario="life_only"):
            self.metrics(src,{"trip_id":[2]}, "LIFE",1,(1,2))
            self.summaries("LIFE",2,None,"Y")
        with self.subTest(scenario="distinct_destinations"):
            # Keep A/X above. B/Y has one WORK trip; A/Z shares T1 only.
            self.sql("INSERT INTO country_list(country_id,country_name) VALUES(2,'B')")
            self.sql("INSERT INTO location_list(location_id,country_id,location_name) VALUES(2,2,'Y'),(3,1,'Z')")
            self.sql("""INSERT INTO trip_list(trip_id,trip_name,in_date,out_date,trip_type)
                        VALUES(3,'T3','2025-01-01','2025-01-02','WORK')""")
            self.sql("""INSERT INTO trip_location_list(trip_location_id,trip_id,country_id,location_id,location_in,location_out)
                        VALUES(5,3,2,2,'2025-01-01','2025-01-01'),(6,1,1,3,'2024-01-02','2024-01-02')""")
            expected = [(1,"LIFE",2,None),(2,"WORK",1,1)]
            for kind, rows in (("country",expected),("location",expected+[(3,"TRIP",1,1)])):
                self.assertEqual(self.sql(f"SELECT {kind}_id,representative_status,actual_visit_count,visit_count "
                                          f"FROM {kind}_visit_count_view ORDER BY 1"),rows)
            manual = deepcopy(src[0])
            manual["countries"].append(dict(manual["countries"][0],id=2,name="B",en="B"))
            manual["cities"].extend([dict(manual["cities"][0],id=2,country_id=2,name="Y"),
                                     dict(manual["cities"][0],id=3,name="Z")])
            manual["trips"].append(dict(id=3,name="T3",start=date(2025,1,1),end=date(2025,1,2),
                                        trip_type="WORK",visible="Y"))
            for vid,tid,cid,lid,d,p in [(5,3,2,2,date(2025,1,1),"WORK"),(6,1,1,3,date(2024,1,2),"TRIP")]:
                manual["city_visits"].append(dict(visit_id=vid,trip_id=tid,country_id=cid,id=lid,
                                                   start=d,end=d,purpose=p,score=None,memo=None,has_link=False))
            with self.connect(self.schema) as db, db.cursor(pymysql.cursors.DictCursor) as cur:
                loaded = load_dashboard(cur)
            for data in (manual,loaded):
                result = build_dashboard(data,{})
                for kind, targets in (("country",[(1,2,2,True),(2,1,1,False)]),
                                      ("city",[(1,2,3,True),(2,1,1,False),(3,1,1,False)])):
                    rank = result["rankings"][kind]
                    self.assertCountEqual([(r["id"],r["count"],r["revisit_events"],r["unlimited"])
                                           for r in rank["finite"]+rank["unlimited"]],targets)
                    rv = result["revisits"][kind]
                    self.assertEqual((rv["count"],rv["total"]),(1,len(targets)))
                self.assertEqual([(r["year"],r["new_countries"],r["new_cities"]) for r in result["years"]],
                                 [(2024,1,2),(2025,1,1)])
                only_b = build_dashboard(data,{"country_id":[2]})
                for kind in ("country","city"):
                    self.assertEqual([r["id"] for r in only_b["rankings"][kind]["finite"]],[2])
                    self.assertEqual(only_b["rankings"][kind]["unlimited"],[])

    def test_scope_first_and_status(self):
        visits = [(1,1,"2022-01-01","TRIP"),(2,2,"2023-03-01","WORK"),(3,3,"2023-05-01","TRIP")]
        trips = [(i,d,d,p,"Y") for i,_,d,p in visits]
        self.seed_metrics(trips,visits,visits)
        self.summaries("WORK",3,3,"N")
        src = self.sources(trips,visits,visits)
        for key, filters, status, n, new, annual in [
            ("all_years",{},"WORK",3,1,[(2022,1,1),(2023,0,2)]),
            ("year_2022",{"year":2022},"TRIP",1,1,[(2022,1,1)]),
            ("year_2023",{"year":2023},"WORK",2,0,[(2023,0,2)]),
            ("may_only",{"trip_id":[3]},"TRIP",1,0,[(2023,0,1)])]:
            with self.subTest(scenario=key):
                self.metrics(src,filters,status,n,(n,n),new=new,annual=annual)

    def test_visibility_and_pick(self):
        visits = [(1,1,"2024-01-01","TRIP"), (2,2,"2024-02-01","WORK"),
                  (3,3,"2024-03-01","LIFE"), (4,4,"2024-04-01","PICK")]
        trips = [(i,d,d,p,"N" if i==2 else "Y") for i,_,d,p in visits]
        self.seed_metrics(trips,visits,visits)
        self.sql("UPDATE trip_list SET is_deleted=1 WHERE trip_id=3")
        active = [visits[0],visits[1],visits[3]]
        src = self.sources([trips[0],trips[1],trips[3]],active,active)
        self.summaries("WORK",2,2,"N")
        for key, filters, status, n in [
            ("all_active",{"calendar_only":False},"WORK",2),("visible_only",{},"TRIP",1),
            ("hidden_included",{"calendar_only":False,"trip_id":[2]},"WORK",1),
            ("hidden_excluded",{"trip_id":[2]},None,0),("pick_only",{"trip_id":[4]},"PICK",0)]:
            with self.subTest(scenario=key):
                self.metrics(src,filters,status,n,(n,n),new=0 if not n else None)
