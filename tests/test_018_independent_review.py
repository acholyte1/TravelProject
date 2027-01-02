"""Counterexamples from Claude's independent review of 7e629de."""
import unittest
from backend_connections import mock_connection
from unittest.mock import patch
from datetime import date

from app import app
from dashboard_018 import build_dashboard
from purpose_018 import DUPLICATE, UNREVIEWED
from test_dashboard_018 import data, trip, visit
from review_018 import prepare_reviews


class ReviewCounterexamples(unittest.TestCase):
    def test_c1_nonoverlap_keeps_life_history_and_first_year(self):
        trips=[trip(1,"2015-01-01",None,"LIFE"),trip(2,"2020-05-01","2020-05-03")]
        visits=[visit(1,1,"2015-01-01","2019-12-31","LIFE"),visit(2,2,"2020-05-01","2020-05-03")]
        for links in ([],[(1,2,DUPLICATE)]):
            rows=data(trips,visits,links=links)
            result=build_dashboard(rows,{"year":2017})
            self.assertEqual(result["years"][0]["valid_city_visits"],1)
            self.assertEqual(result["years"][0]["valid_country_visits"],1)
            self.assertEqual(result["city_count"],1)
            result=build_dashboard(rows,{})
            self.assertEqual(next(y for y in result["years"] if y["year"]==2015)["new_cities"],1)
            self.assertEqual(next(y for y in result["years"] if y["year"]==2020)["new_cities"],0)
            if links:
                self.assertEqual(result["all_unreviewed_count"],1)  # stale/disjoint saved decision

    def test_c1_one_confirmed_pair_does_not_suppress_other_year(self):
        trips=[trip(1,"2015-01-01",None,"LIFE"),trip(2,"2015-05-02","2015-05-03"),trip(3,"2016-07-02","2016-07-03")]
        visits=[visit(1,1,"2015-05-02","2016-12-31","LIFE"),visit(2,2,"2015-05-02","2015-05-03"),visit(3,3,"2016-07-02","2016-07-03")]
        for links,count,warnings in [([],2,2),([(1,2,DUPLICATE)],2,1),([(1,2,DUPLICATE),(1,3,DUPLICATE)],1,0)]:
            rows=data(trips,visits,links=links)
            result=build_dashboard(rows,{"year":2016})
            self.assertEqual(result["years"][0]["valid_city_visits"],count)
            self.assertEqual(result["all_unreviewed_count"],warnings)
            self.assertEqual(result["revisits"]["city"]["rate"],100 if count==2 else 0)

    def test_h1_open_and_unknown_life_are_candidates_not_observed_years(self):
        trips=[trip(1,"2015-01-01",None,"LIFE"),trip(2,"2020-05-01","2020-05-03")]
        for start in ("2015-01-01",None):
            visits=[visit(1,1,start,None,"LIFE"),visit(2,2,"2020-05-01","2020-05-03")]
            rows=data(trips,visits)
            _,normalized,candidates=prepare_reviews(rows)
            self.assertEqual(len(candidates),1)
            self.assertEqual(candidates[0]["state"],UNREVIEWED)
            self.assertNotIn(2020,normalized["location"][0]["years"])
            self.assertEqual(build_dashboard(rows,{"year":2020})["all_unreviewed_count"],1)
            self.assertEqual(build_dashboard(rows,{"year":2020})["years"][0]["valid_city_visits"],1)

    def test_open_life_confirmed_same_year_only_and_disjoint_same_year(self):
        trips=[trip(1,"2015-01-01",None,"LIFE"),trip(2,"2015-05-01","2015-05-03"),
               trip(3,"2020-05-01","2020-05-03")]
        for end,count,stale in [(None,1,False),("2015-01-03",2,True)]:
            visits=[visit(1,1,"2015-01-01",end,"LIFE"),
                    visit(2,2,"2015-05-01","2015-05-03"),visit(3,3,"2020-05-01","2020-05-03")]
            rows=data(trips,visits,links=[(1,2,DUPLICATE)])
            result=build_dashboard(rows,{"year":2015})
            self.assertEqual(result["years"][0]["valid_city_visits"],count)
            self.assertEqual(result["years"][0]["new_cities"],1)
            result=build_dashboard(rows,{"year":2020})
            self.assertEqual(result["years"][0]["valid_city_visits"],1)
            _,_,candidates=prepare_reviews(rows)
            self.assertEqual(next(c for c in candidates if c["ordinary_id"]==2)["stale"],stale)

    def test_h2_review_only_offline_mode_is_not_legacy_ui(self):
        with patch.dict(app.config,TRAVEL_018_REVIEW_ONLY=True):
            with mock_connection() as connect, patch("services.reviews.load_reviews",return_value=({}, {}, [])) as load:
                r=app.test_client().get("/dashboard/reviews")
                self.assertEqual(r.status_code,200)
                connect.assert_called_once_with()
                load.assert_called_once()
                connect.reset_mock()
                for method,path in [("get","/dashboard"),("post","/countries/add"),("post","/trips/1/edit")]:
                    response=getattr(app.test_client(),method)(path)
                    self.assertEqual(response.status_code,503)
                    connect.assert_not_called()
                    load.assert_called_once()

    def test_r1_filtered_duplicate_representative_preserves_visible_visit(self):
        # The relation survives in every scope, but suppression needs its
        # ordinary counterpart in the visible evidence for that year.
        trips = [trip(1,"2015-01-01",None,"LIFE"),
                 trip(2,"2015-05-01","2015-05-03",visible="N")]
        cities = [visit(1,1,"2015-05-01","2015-05-03","LIFE"),
                  visit(2,2,"2015-05-01","2015-05-03")]
        for country_rows in ([], [visit(11,1,"2015-05-01","2015-05-03","LIFE",city=False),
                                  visit(12,2,"2015-05-01","2015-05-03",city=False)],
                                  [visit(12,2,"2015-05-01","2015-05-03",city=False)]):
            rows = data(trips,cities,country_rows,[(1,2,DUPLICATE)])
            if len(country_rows)==2:
                rows["country_reviews"] = [dict(life_visit_id=11,ordinary_visit_id=12,state=DUPLICATE)]
            for scope in ({}, {"year":2015}, {"calendar_only":False}, {"calendar_only":False,"year":2015},
                          {"calendar_only":False,"trip_id":[1]}, {"calendar_only":False,"trip_id":[1],"year":2015},
                          {"calendar_only":False,"trip_id":[2],"year":2015}):
                with self.subTest(country_rows=len(country_rows),scope=scope):
                    result=build_dashboard(rows,scope)
                    y=next(y for y in result["years"] if y["year"]==2015)
                    for kind,plural in (("country","countries"),("city","cities")):
                        self.assertEqual(result[kind+"_count"],1)
                        self.assertEqual(y[plural],1)
                        self.assertEqual(y["new_"+plural],1)
                        self.assertEqual(y["valid_"+kind+"_visits"],1)
                        self.assertEqual(result["revisits"][kind]["rate"],0)
                        self.assertEqual(result["revisits"][kind]["total"],1)
                    self.assertEqual(result["all_unreviewed_count"],0)
                    self.assertEqual(result["unreviewed_count"],0)

    def test_r2_country_city_year_evidence_is_identical_in_full_and_annual_scope(self):
        trips=[trip(1,"2015-01-01",None,"LIFE")]
        for country_start,country_end,city_start,city_end,expected in [
            (None,None,"2018-04-01","2018-04-03",{2018:1}),
            ("2016-01-01","2016-01-03","2018-04-01","2018-04-03",{2016:1,2018:1}),
            ("2018-04-01","2018-04-03","2018-04-01","2018-04-03",{2018:1}),
            ("2018-04-01","2018-04-03","2017-12-31","2019-01-01",{2017:1,2018:1,2019:1}),
        ]:
            rows=data(trips,[visit(1,1,city_start,city_end,"LIFE")],
                      [visit(11,1,country_start,country_end,"LIFE",city=False)])
            all_years=build_dashboard(rows,{})
            self.assertEqual(all_years["rankings"]["country"]["unlimited"][0]["count"],1)
            for year,count in expected.items():
                with self.subTest(country_start=country_start,city_start=city_start,year=year):
                    annual=build_dashboard(rows,{"year":year})
                    full=next(y for y in all_years["years"] if y["year"]==year)
                    self.assertEqual(full["countries"],count)
                    self.assertEqual(full["valid_country_visits"],count)
                    for key in ("countries","valid_country_visits","cities","valid_city_visits","new_countries","new_cities"):
                        self.assertEqual(full[key],annual["years"][0][key],key)
                    self.assertEqual(annual["country_count"],count)
                    self.assertEqual(annual["rankings"]["country"]["unlimited"][0]["count"],1)
        # A destination's representative state can change from year to year.
        # The yearly table must use the same state as the annual query, even
        # when the all-period map/ranking has a different rollup.
        trips=[trip(1,"2015-01-01",None,"LIFE"),trip(2,"2018-04-01","2018-04-03")]
        rows=data(trips,[visit(1,1,"2015-05-01","2015-05-03","LIFE"),
                          visit(2,2,"2018-04-01","2018-04-03")])
        for scope in ({"status":"TRIP"},{"status":"LIFE"},{"country_id":[1]},
                      {"location_id":[10]},{"trip_id":[1]},{"calendar_only":False}):
            full=build_dashboard(rows,scope)
            for year in (2015,2018):
                annual=build_dashboard(rows,dict(scope,year=year))["years"][0]
                row=next((y for y in full["years"] if y["year"]==year),None)
                with self.subTest(scope=scope,year=year):
                    for key in ("count","days","countries","valid_country_visits","cities","valid_city_visits","new_countries","new_cities"):
                        self.assertEqual((row or {}).get(key,0),annual[key],key)

    def test_n1_one_life_country_with_multiyear_city_is_one_visit(self):
        trips=[trip(1,"2015-01-01",None,"LIFE")]
        countries=[visit(11,1,"2015-01-01",None,"LIFE",city=False)]
        cities=[visit(1,1,"2015-03-01","2017-12-31","LIFE")]
        rows=data(trips,cities,countries)
        full=build_dashboard(rows,{})
        self.assertEqual(full["rankings"]["country"]["unlimited"][0]["count"],1)
        self.assertEqual(full["rankings"]["country"]["unlimited"][0]["revisit_events"],1)
        self.assertEqual(full["revisits"]["country"]["rate"],0)
        for year in (2015,2016,2017):
            annual=build_dashboard(rows,{"year":year})
            y=next(y for y in full["years"] if y["year"]==year)
            self.assertEqual(y,annual["years"][0])
            self.assertEqual(y["valid_country_visits"],1)
            self.assertEqual(annual["revisits"]["country"]["rate"],0)
        self.assertEqual(full["years"][0]["new_countries"],1)

    def test_n1_country_life_cities_and_mixed_purposes_dedup_by_trip(self):
        trips=[trip(1,"2015-01-01",None,"LIFE")]
        countries=[visit(11,1,"2015-01-01",None,"LIFE",city=False)]
        for second_purpose in ("LIFE","WORK"):
            cities=[visit(1,1,"2015-03-01","2017-12-31","LIFE"),
                    dict(visit(2,1,"2016-03-01","2017-12-31",second_purpose),id=20)]
            rows=data(trips,cities,countries)
            rows["cities"].append(dict(rows["cities"][0],id=20,name="Osaka"))
            for scope in ({},{"year":2016},{"year":2017},{"location_id":[10,20]},
                          {"country_id":[1]},{"trip_id":[1]}):
                with self.subTest(second=second_purpose,scope=scope):
                    full=build_dashboard(rows,scope)
                    self.assertEqual(full["rankings"]["country"]["unlimited"][0]["revisit_events"],1)
                    self.assertEqual(full["revisits"]["country"]["rate"],0)
                    self.assertTrue(all(y["valid_country_visits"]==1 for y in full["years"]))
            # A genuinely distinct LIFE trip must remain a second visit,
            # even if its known date is the same as the first trip's date.
            separate=dict(rows,trips=trips+[trip(2,"2015-01-01",None,"LIFE")],
                          country_visits=countries+[visit(12,2,"2015-01-01",None,"LIFE",city=False)])
            result=build_dashboard(separate,{})
            self.assertEqual(result["rankings"]["country"]["unlimited"][0]["revisit_events"],2)
            self.assertEqual(result["revisits"]["country"]["rate"],100)
