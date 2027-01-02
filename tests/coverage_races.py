"""HTTP concurrency contracts. Each request gets a dedicated connection."""
from unittest.mock import patch

from app import app
from coverage_locks import NAME, OWNER, Pair, background, control, observe, query, until

DETAIL = {"X-Trip-Detail":"1"}
COUNTRY = "이미 등록된 국가입니다."
CITY = "선택한 국가에 이미 등록된 도시입니다."


def request(path, data, *, detail=False, json=False):
    def send():
        args = {"json" if json else "data":data}
        return app.test_client().post(path, headers=DETAIL if detail else {}, **args)
    return send


def country(en, ko="", pk=None, code=""):
    return request("/countries/" + (f"{pk}/edit" if pk else "add"),
                   dict(country_name=en, country_name_ko=ko, map_code=code))


def city(en, ko="", pk=None, cid=1):
    return request("/locations/" + (f"{pk}/edit" if pk else "add"),
                   dict(location_name=en, location_name_ko=ko, country_id=cid))


def edit_city(purpose, day="2024-01-01"):
    return request("/trips/1/countries/1/locations", dict(action="edit", trip_location_id=1,
                   location_id=1, location_in=day, location_out="2024-01-03", visit_purpose=purpose), detail=True)


class RaceCoverage:
    def pair(self, first, second, mode="row", inspect=None):
        race = Pair(self, mode, inspect)
        result = race.run(first, second)
        self.last_trace = race.trace
        return result

    def codes(self, results, *expected):
        self.assertEqual([r.status_code for r in results], list(expected),
                         [r.text[:250] for r in results if r.status_code not in expected])

    def duplicate(self, first, second, *, nation=False, mode="row"):
        a,b = self.pair(first, second, mode)
        self.codes([a,b],302,200)
        self.assertEqual(a.location, "/countries" if nation else "/locations")
        self.assertIn(COUNTRY if nation else CITY, b.text)
        for trace in self.last_trace:
            if not nation:
                locks = [stmt for stmt,_ in trace if stmt.endswith("FOR UPDATE")]
                self.assertIn("FROM country_list",locks[0])
                self.assertIn("FROM location_list",locks[1])
            else:
                self.assertEqual(any("GET_LOCK" in stmt for stmt,_ in trace), mode=="name")
        self.assertNotIn(("commit",None), self.last_trace[1])

    def test_country_name_race(self):
        with self.subTest(scenario="g01_add_en"):
            self.duplicate(country("Alpha"),country("Alpha"),nation=True)
            self.assertIn(("error",1062), self.last_trace[1])
            self.assertIn(("rollback",None), self.last_trace[1])
            self.assertEqual(self.sql("SELECT country_name_ko FROM country_list WHERE country_name='Alpha'"),[(None,)])
        with self.subTest(scenario="g02_add_ko"):
            self.duplicate(country("Beta","동일"),country("Gamma","동일"),nation=True,mode="name")
            self.assertEqual(self.sql("SELECT country_name FROM country_list WHERE country_name_ko='동일'"),[("Beta",)])
        with self.subTest(scenario="g02_edit_ko"):
            self.sql("INSERT INTO country_list(country_id,country_name) VALUES(20,'Left'),(21,'Right')")
            self.duplicate(country("Left","공통",20),country("Right","공통",21),nation=True,mode="name")
            self.assertEqual(self.sql("SELECT country_id,country_name_ko FROM country_list WHERE country_id IN (20,21) ORDER BY 1"),
                             [(20,"공통"),(21,None)])

    def test_city_name_race(self):
        for key,en,ko,other,alt in [("same_en","X","가","X","나"),("same_ko","Y","다","Z","다")]:
            with self.subTest(scenario=key):
                self.duplicate(city(en,ko),city(other,alt))
                self.assertEqual(self.sql("SELECT location_name,location_name_ko FROM location_list WHERE country_id=1 "
                                          "AND (location_name=%s OR location_name_ko=%s)",(other,alt)),[(en,ko)])

    def second_country(self):
        self.sql("INSERT INTO country_list(country_id,country_name) VALUES(2,'Second')")
        self.sql("INSERT INTO location_list(location_id,country_id,location_name) VALUES(2,2,'Second city')")

    def test_city_name_by_country(self):
        with self.subTest(scenario="different_countries"):
            self.second_country()
            self.codes(self.pair(city("X"),city("X",cid=2),"parallel"),302,302)
            self.assertEqual(self.sql("SELECT country_id FROM location_list WHERE location_name='X' ORDER BY 1"),[(1,),(2,)])
        for key, populated in (("insert_empty",False),("insert_populated",True)):
            with self.subTest(scenario=key):
                self.concurrent_inserts(populated)

    def concurrent_inserts(self, populated, iteration=0):
        # Empty countries share the gap after the last city. Populated ones
        # have their own index ranges. Both requests stop just before INSERT.
        left = 10 + 2*iteration + 10*int(populated)
        ids = (left,left+1)
        for cid in ids:
            self.sql("INSERT INTO country_list(country_id,country_name) VALUES(%s,%s)",(cid,f"C{cid}"))
            if populated:
                self.sql("INSERT INTO location_list(country_id,location_name) VALUES(%s,'Seed')",(cid,))
        before = self.sql("SELECT * FROM location_list ORDER BY location_id")
        target = f"Shared-{left}"
        # Exercise the real production HTTP exception boundary, not TESTING's re-raise.
        with patch.dict(app.config, PROPAGATE_EXCEPTIONS=False):
            responses = self.pair(city(target,cid=left),city(target,cid=left+1),"insert")
        saved = []
        deadlocks = 0
        for cid, response, trace in zip(ids,responses,self.last_trace):
            errors = [value for stmt,value in trace if stmt=="error"]
            locks = [stmt for stmt,_ in trace if stmt.endswith("FOR UPDATE")]
            self.assertIn("FROM country_list",locks[0])
            self.assertIn("FROM location_list",locks[1])
            if errors:
                # Q3 known defect only: no other exception may explain a 500.
                self.assertFalse(populated, "unexpected deadlock in populated ranges")
                self.assertEqual(errors,[1213])
                self.assertEqual(response.status_code,500)
                self.assertNotIn(("commit",None),trace)
                deadlocks += 1
            else:
                self.assertEqual(response.status_code,302)
                self.assertEqual(response.location,"/locations")
                self.assertEqual(trace.count(("commit",None)),1)
                saved.append((cid,))
        self.assertLessEqual(deadlocks,1)
        rows = self.sql("SELECT country_id FROM location_list WHERE location_name=%s ORDER BY 1",(target,))
        self.assertEqual(rows,saved)
        self.assertEqual(self.sql("SELECT * FROM location_list WHERE location_name<>%s ORDER BY location_id",(target,)),before)
        print("G04", "populated" if populated else "empty", "Q3-1213" if deadlocks else "policy-ok",
              "HTTP", [r.status_code for r in responses], "committed",rows,"rolled_back",deadlocks,flush=True)

    def test_city_rename_race(self):
        for key in ("rename_first","add_first","edit_pair"):
            with self.subTest(scenario=key):
                self.sql("DELETE FROM location_list")
                self.sql("INSERT INTO location_list(location_id,country_id,location_name) VALUES(1,1,'Y'),(2,1,'Z')")
                edit = city("X",pk=1)
                other = city("X",pk=2 if key=="edit_pair" else None)
                self.duplicate(*([other,edit] if key=="add_first" else [edit,other]))
                rows = self.sql("SELECT location_id,location_name FROM location_list ORDER BY 1")
                self.assertEqual(rows[:2],[(1,"Y" if key=="add_first" else "X"),(2,"Z")])
                self.assertEqual([name for _,name in rows[2:]],["X"] if key=="add_first" else [])

    def test_city_move_race(self):
        self.second_country()
        self.sql("INSERT INTO trip_location_list(trip_id,country_id,location_id) VALUES(1,1,1)")
        for key in ("move_first","add_first"):
            with self.subTest(scenario=key):
                self.sql("DELETE FROM location_list WHERE location_id>2")
                self.sql("UPDATE location_list SET country_id=1,location_name='X' WHERE location_id=1")
                move, add = city("X",pk=1,cid=2), city("X",cid=2)
                self.duplicate(*([move,add] if key=="move_first" else [add,move]))
                rows = self.sql("SELECT location_id,country_id FROM location_list WHERE location_name='X' ORDER BY 1")
                if key=="move_first":
                    self.assertEqual(rows,[(1,2)])
                else:
                    self.assertEqual(len(rows),2)
                    self.assertEqual(rows[0],(1,1))
                    self.assertEqual(rows[1][1],2)
                self.assertEqual(self.sql("SELECT country_id,location_id FROM trip_location_list"),[(1,1)])

    def test_country_global_lock(self):
        for key, mode, ko in [("with_ko","name","나"),("without_ko","free","")]:
            with self.subTest(scenario=key):
                self.sql("DELETE FROM country_list WHERE country_id<>1")
                self.codes(self.pair(country("A","가"), country("B",ko),mode),302,302)
                self.assertEqual(any("GET_LOCK" in stmt for stmt,_ in self.last_trace[1]),bool(ko))
                self.assertEqual(self.sql("SELECT country_name,country_name_ko FROM country_list WHERE country_id<>1 ORDER BY 1"),
                                 [("A","가"),("B",ko or None)])

    def test_country_duplicate_feedback(self):
        # G-14 compatibility only. Update map cases when separate feedback is approved.
        self.sql("UPDATE country_list SET map_code='JPN' WHERE country_id=1")
        self.sql("INSERT INTO country_list(country_id,country_name,map_code) VALUES(2,'B','USA')")
        original = self.sql("SELECT * FROM country_list ORDER BY country_id")
        for key in ("add_name","add_map","edit_name","edit_map"):
            with self.subTest(scenario=key):
                code = key.endswith("map")
                en = "New" if code else "Test country"
                db = self.connect(self.schema)
                race = Pair(self,"row")
                race.watch(db,1)
                self.request_context.observer = db
                response = country(en,pk=2 if key.startswith("edit") else None,code="JPN" if code else "FRA")()
                self.codes([response],200)
                self.assertIn(COUNTRY,response.text)
                self.assertIn(en,response.text)
                self.assertEqual(("error",1062) in race.trace[1],code)
                self.assertEqual(("rollback",None) in race.trace[1],code)
                self.assertEqual(self.sql("SELECT * FROM country_list ORDER BY country_id"),original)

    def test_lock_recovery(self):
        with self.subTest(scenario="name_timeout_retry"):
            with control() as blocker, control() as observer:
                self.assertEqual(query(blocker,"SELECT GET_LOCK(%s,0)",(NAME,)),((1,),))
                db = self.connect(self.schema)
                def attempt():
                    self.request_context.observer = db
                    return country("Retry","재시도")()
                job = background(attempt)
                observe(observer,blocker.thread_id(),db.thread_id(),True)
                response = job.result(8)
                self.codes([response],200)
                self.assertIn("다른 국가를 등록 중입니다.",response.text)
                self.assertEqual(self.sql("SELECT country_id FROM country_list WHERE country_name='Retry'"),[])
            until(lambda: self.sql(OWNER)==[(None,)],"name lock remained")
            self.codes([country("Retry","재시도")()],302)
            self.assertEqual(self.sql("SELECT country_name_ko FROM country_list WHERE country_name='Retry'"),[("재시도",)])
            until(lambda: self.sql(OWNER)==[(None,)],"retry lock remained")

    def seed_pair(self):
        self.sql("DELETE FROM trip_location_list")
        self.sql("DELETE FROM trip_country_list")
        self.sql("UPDATE trip_list SET trip_type='TRIP',in_date='2024-01-01',out_date='2024-01-31'")
        self.sql("UPDATE trip_list SET trip_name='First trip' WHERE trip_id=1")
        self.sql("""INSERT INTO trip_country_list(trip_country_id,trip_id,country_id,in_date,out_date)
                    VALUES(2,1,2,'2024-01-01','2024-01-31'),(1,1,1,'2024-01-01','2024-01-31')""")
        self.sql("""INSERT INTO trip_location_list(trip_location_id,trip_id,country_id,location_id,trip_country_id,location_in,location_out)
                    VALUES(2,1,2,2,2,'2024-01-01','2024-01-03'),(1,1,1,1,1,'2024-01-01','2024-01-03')""")

    def test_trip_and_visit_purpose_race(self):
        self.second_country()
        for key in ("trip_first","visit_first","review_rollback"):
            with self.subTest(scenario=key):
                self.seed_pair()
                conflict = key=="review_rollback"
                if conflict:
                    self.sql("""INSERT INTO trip_country_list(trip_country_id,trip_id,country_id,in_date,out_date)
                                VALUES(3,2,1,'2024-01-01','2024-01-03')""")
                trip = request("/trips/1/edit"+("?modal=edit" if conflict else ""),
                               dict(trip_type="LIFE" if conflict else "WORK",trip_name="Changed",
                                    in_date="2024-01-01",out_date="2024-01-31",calendar_visible_yn="Y"))
                visit = edit_city("WORK" if conflict else "TRIP")
                def rolled_back():
                    self.assertEqual(self.sql("SELECT trip_type,trip_name FROM trip_list WHERE trip_id=1"),[("TRIP","First trip")])
                    self.assertEqual(self.sql("SELECT * FROM trip_country_review"),[])
                if key=="visit_first":
                    b,a = self.pair(visit,trip)
                elif conflict:
                    a,b = self.pair(trip,visit,"rollback",rolled_back)
                    self.assertTrue(a.json["review_candidates"])
                    self.assertEqual([candidate["other_id"] for candidate in a.json["review_candidates"]],["country:1:3"])
                else:
                    a,b = self.pair(trip,visit)
                self.codes([a,b],409 if conflict else 302,200)
                for i, trace in enumerate(self.last_trace):
                    locks = [(stmt.split(" FROM ")[1].split()[0],params[0]) for stmt,params in trace
                             if stmt.endswith("FOR UPDATE") and " FROM " in stmt]
                    expected = [("trip_list",1)]
                    keys = [1,2] if i==int(key=="visit_first") else [1]
                    expected += [(table,k) for table in ("country_list","location_list") for k in keys]
                    self.assertEqual(locks,expected)
                self.assertEqual(self.sql("SELECT trip_type FROM trip_list WHERE trip_id=1"),[("TRIP" if conflict else "WORK",)])
                self.assertEqual(self.sql("SELECT trip_country_id,visit_purpose FROM trip_location_list ORDER BY 1"),
                                 [(1,"WORK" if conflict else "TRIP"),(2,None)])
                self.assertEqual(self.sql("SELECT location_id,purpose FROM trip_location_purpose_view ORDER BY 1"),
                                 [(1,"WORK" if conflict else "TRIP"),(2,"TRIP" if conflict else "WORK")])
                for kind in ("country","location"):
                    self.assertEqual(self.sql(f"SELECT * FROM trip_{kind}_review"),[])

    def test_review_delete_race(self):
        self.sql("UPDATE trip_list SET trip_type=IF(trip_id=1,'LIFE','TRIP'),in_date='2024-01-01',out_date='2024-01-03'")
        for kind in ("country","location"):
            table = f"trip_{kind}_list"
            for order in ("after_lookup","after_commit","review_first"):
                with self.subTest(scenario=kind+"_"+order):
                    self.sql("DELETE FROM trip_location_list")
                    self.sql("DELETE FROM trip_country_list")
                    fields = "in_date,out_date" if kind=="country" else "location_in,location_out,location_id"
                    values = "'2024-01-01','2024-01-03'" + (",1" if kind=="location" else "")
                    self.sql(f"INSERT INTO {table}(trip_{kind}_id,trip_id,country_id,{fields}) VALUES(1,1,1,{values}),(2,2,1,{values})")
                    review = request("/dashboard/reviews",dict(kind=kind,life_visit_id=1,
                                     ordinary_visit_id=2,state="confirmed_duplicate"))
                    delete = request("/trips/1/visits/delete",dict(kind=kind,visit_id=1),detail=True)
                    retained = self.sql(f"SELECT * FROM {table} WHERE trip_id=2")
                    def committed():
                        self.assertEqual(self.sql(f"SELECT life_visit_id,ordinary_visit_id,state FROM trip_{kind}_review"),
                                         [(1,2,"confirmed_duplicate")])
                    from services.reviews import save_review,load_reviews
                    with patch("services.reviews.save_review",wraps=save_review) as save, patch("services.reviews.load_reviews",wraps=load_reviews) as load:
                        if order=="after_lookup":
                            d,r = self.pair(delete,review,kind+"_list")
                            self.codes([d,r],200,409)
                            self.assertIn("변경",r.json["error"])
                            self.assertEqual(load.call_count,1)
                            self.assertTrue(any(" AS target FROM " in stmt for stmt,_ in self.last_trace[1]))
                        elif order=="after_commit":
                            d = delete()
                            self.assertEqual(self.sql(f"SELECT * FROM {table}"),retained)
                            with patch("repositories.locks.lock_018_destinations",side_effect=AssertionError("unexpected destination lock")):
                                r = review()
                            self.codes([d,r],200,422)
                            self.assertIn("찾을 수 없습니다",r.json["error"])
                            self.assertEqual(load.call_count,0)
                        else:
                            r,d = self.pair(review,delete,kind+"_list",inspect=committed)
                            self.codes([r,d],303,200)
                        self.assertEqual(save.call_count,int(order=="review_first"))
                    self.assertEqual(self.sql(f"SELECT * FROM {table}"),retained)
                    self.assertEqual(self.sql(f"SELECT * FROM trip_{kind}_review"),[])
                    from dashboard_018 import build_dashboard,load_dashboard
                    import pymysql
                    with self.connect(self.schema) as db, db.cursor(pymysql.cursors.DictCursor) as cur:
                        stats = build_dashboard(load_dashboard(cur),{})
                    rows = stats["rankings"]["country" if kind=="country" else "city"]["finite"]
                    self.assertEqual([(x["id"],x["revisit_events"]) for x in rows],[(1,1)])

    def test_order_visit_edit_race(self):
        self.second_country()
        self.sql("UPDATE location_list SET country_id=1 WHERE location_id=2")
        for key in ("order_first","edit_first"):
            with self.subTest(scenario=key):
                self.seed_pair()
                self.sql("UPDATE trip_location_list SET country_id=1,trip_country_id=1 WHERE location_id=2")
                self.sql("DELETE FROM trip_country_list WHERE country_id=2")
                version,ids = self.order_snapshot()
                self.assertEqual(ids,[1,2])
                order = request("/trips/1/city-order",dict(version=version,groups=[[2,1]]),json=True)
                edit = edit_city("WORK","2024-01-02")
                if key=="order_first":
                    self.codes(self.pair(order,edit),200,200)
                    self.assertEqual(self.ranks(),{1:None,2:1})
                else:
                    self.codes(self.pair(edit,order),200,409)
                    self.assertFalse(any("SET sort_order" in stmt for stmt,_ in self.last_trace[1]))
                    self.assertEqual(self.ranks(),{1:None,2:None})
                self.assertNotEqual(self.order_snapshot()[0],version)
                self.assertEqual(self.sql("SELECT trip_location_id,trip_country_id,DAY(location_in) FROM trip_location_list ORDER BY 1"),
                                 [(1,1,2),(2,1,1)])
