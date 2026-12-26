"""Counterexamples from Claude's independent review of 7e629de."""
import unittest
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
        with patch.dict(app.config,TRAVEL_018_ENABLED=False,TRAVEL_018_REVIEW_ONLY=True):
            with patch("app.get_connection") as connect, patch("review_018.load_reviews",return_value=({}, {}, [])):
                r=app.test_client().get("/dashboard/reviews")
                self.assertEqual(r.status_code,200)
                connect.reset_mock()
                for method,path in [("get","/dashboard"),("post","/countries/add"),("post","/trips/1/edit")]:
                    response=getattr(app.test_client(),method)(path)
                    self.assertEqual(response.status_code,503)
                connect.assert_not_called()
