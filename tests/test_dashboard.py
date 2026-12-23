import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

from dashboard import build_dashboard, load_dashboard
from app import app


def day(text):
    return date.fromisoformat(text) if text else None


def master(ident, name, region, status="TRIP", unlimited="N", en=None):
    return dict(id=ident, name=name, en=en or name, region_id=region, status=status, unlimited=unlimited)


def city(ident, name, country, status="TRIP", unlimited="N"):
    return dict(id=ident, name=name, country_id=country, status=status, unlimited=unlimited)


def trip(ident, start, end, visible="Y", name=None):
    return dict(id=ident, name=name or f"여행 {ident}", start=day(start), end=day(end), visible=visible)


def visit(ident, trip_id, place_id, country_id, start, end, score=None, **kwargs):
    return dict(visit_id=ident, trip_id=trip_id, id=place_id, country_id=country_id,
                start=day(start), end=day(end), score=score, **kwargs)


def fixture():
    return dict(
        regions=[dict(id=1, name="아시아"), dict(id=2, name="유럽")],
        countries=[master(1,"대한민국",1,"STAY","Y","Korea Republic"),
                   master(2,"일본",1), master(3,"벨기에",2,"STAY"),
                   master(4,"그리스",2,"WANT"), master(5,"미분류",None,"WANT")],
        cities=[city(11,"서울",1,"STAY","Y"),city(21,"도쿄",2),city(31,"브뤼셀",3,"STAY"),
                city(41,"아테네",4,"WANT")],
        trips=[trip(1,"2023-12-30","2024-01-03"),trip(2,"2024-03-01","2024-03-04"),
               trip(3,"2024-03-03","2024-03-05"),trip(4,"2024-06-01","2024-06-01"),
               trip(5,"1990-01-01","2025-01-01","N","인생"),trip(6,"2025-01-01",None)],
        country_visits=[
            visit(1,1,2,2,"2023-12-30","2024-01-03",8),
            visit(2,1,2,2,"2024-01-01","2024-01-02",9),
            visit(3,2,2,2,"2024-03-01","2024-03-04",10),
            visit(4,3,3,3,"2024-03-03","2024-03-05"),
            visit(5,4,1,1,"2024-06-01","2024-06-01",5),
            visit(6,5,1,1,"1990-01-01","2025-01-01",5),
        ],
        city_visits=[
            visit(1,1,21,2,"2023-12-30","2024-01-03",8,memo="  기록 ",has_link=1),
            visit(2,1,21,2,"2024-01-01","2024-01-02",None,memo="  ",has_link=0),
            visit(3,2,21,2,"2024-03-01","2024-03-04",9,memo=None,has_link=1),
            visit(4,3,31,3,"2024-03-03","2024-03-05",9,memo=None,has_link=0),
            visit(5,4,11,1,"2024-06-01","2024-06-01",5,memo=None,has_link=0),
        ],
    )


class DashboardTests(unittest.TestCase):
    def test_counts_ratings_and_status_independent(self):
        result=build_dashboard(fixture(),{})
        self.assertEqual(result["trip_count"],5)
        self.assertEqual(result["hidden_count"],1)
        self.assertEqual(result["total_days"],9)
        self.assertEqual(result["incomplete"],1)
        self.assertEqual(result["country_count"],3)
        self.assertEqual([r["countries"] for r in result["status_counts"]],[1,2,2])
        self.assertEqual(result["rankings"]["country"]["finite"][0]["count"],2)
        self.assertEqual(result["rankings"]["country"]["finite"][0]["avg"],Decimal(9))
        self.assertEqual(result["rankings"]["country"]["unlimited"][0]["count"],1)
        self.assertEqual(result["ratings"]["country"]["rated"],4)
        self.assertEqual(result["ratings"]["country"]["unrated"],1)
        self.assertEqual(result["completeness"][1]["count"],2)
        self.assertEqual(result["revisits"]["country"]["rate"],50.0)
        self.assertEqual(result["streak"],3)
        self.assertEqual(result["gap"]["days"],87)

    def test_year_boundary_and_first_ever(self):
        result=build_dashboard(fixture(),{"year":2024})
        self.assertEqual(result["total_days"],7)
        self.assertEqual(result["trip_count"],4)
        y=result["years"][0]
        self.assertEqual(y["count"],3)
        self.assertEqual(y["countries"],3)
        self.assertEqual(y["new_countries"],2)
        self.assertEqual(result["status_counts"][-1]["countries"],0)
        self.assertEqual(build_dashboard(fixture(),{"year":2025})["trip_count"],1)

    def test_domestic_and_wishlist(self):
        result=build_dashboard(fixture(),{"exclude_domestic":True})
        self.assertEqual(result["trip_count"],3)
        self.assertEqual(result["country_count"],2)
        self.assertEqual(result["status_counts"][1]["countries"],1)
        self.assertEqual(result["status_counts"][2]["countries"],2)
        self.assertFalse(result["rankings"]["country"]["unlimited"])
        want=build_dashboard(fixture(),{"status":"WANT"})
        self.assertEqual(want["trip_count"],0)
        self.assertEqual(want["status_counts"][-1]["countries"],2)
        self.assertEqual(want["status_counts"][-1]["cities"],1)
        self.assertEqual(want["ratings"]["country"]["average"],None)

    def test_selected_city_and_trips_and_region(self):
        result=build_dashboard(fixture(),{"trip_id":[1,3],"location_id":[21]})
        self.assertEqual((result["trip_count"],result["country_count"],result["city_count"]),(1,1,1))
        self.assertEqual(result["rankings"]["country"]["finite"][0]["count"],1)
        self.assertEqual(result["ratings"]["country"]["average"],Decimal("8.5"))
        europe=build_dashboard(fixture(),{"region_id":2})
        self.assertEqual(europe["trip_count"],1)
        self.assertEqual(europe["region_rows"][0]["total"],2)
        self.assertEqual(europe["region_rows"][0]["want"],1)

    def test_hidden_scope_is_explicit(self):
        result=build_dashboard(fixture(),{"calendar_only":False})
        self.assertEqual(result["trip_count"],6)
        self.assertEqual(result["highlights"][0]["trip"]["name"],"인생")
        self.assertEqual(result["hidden_count"],0)

    def test_sort_and_highlights_overlap(self):
        result=build_dashboard(fixture(),{"sort":"latest"})
        self.assertEqual(result["rankings"]["country"]["finite"][0]["name"],"벨기에")
        self.assertEqual(result["highlights"][2]["trip"]["id"],1)
        self.assertEqual(result["highlights"][3]["value"],"0일")
        self.assertEqual(result["ratings"]["city"]["top"][0]["name"],"브뤼셀")
        self.assertEqual(build_dashboard(fixture(),{"trip_id":[2,3]})["gap"],None)

    def test_no_data_and_missing_dates(self):
        result=build_dashboard({k:[] for k in fixture()}, {})
        self.assertEqual(result["trip_count"],0)
        self.assertIsNone(result["ratings"]["country"]["average"])
        self.assertEqual(result["years"],[])
        self.assertEqual(result["completeness"][0]["rate"],None)

    def test_master_country_change_preserves_recorded_parent(self):
        data=fixture()
        data["cities"][1]["country_id"]=3
        result=build_dashboard(data,{"country_id":[2],"location_id":[21],"trip_id":[1]})
        self.assertEqual(result["city_count"],1)
        self.assertEqual(result["country_count"],1)
        self.assertEqual(result["status_counts"][0]["cities"],1)
        # Historical country is Japan even when current master parent is Belgium.
        self.assertEqual(result["region_rows"][0]["name"],"아시아")

    def test_route_validation_partial_error_and_escaping(self):
        with patch("app.get_connection",return_value=MagicMock()), patch("dashboard.load_dashboard",return_value=fixture()):
            data=fixture()
            data["trips"][0]["name"]="<script>bad()</script>"
            with patch("dashboard.load_dashboard",return_value=data):
                response=app.test_client().get("/dashboard")
                self.assertEqual(response.status_code,200)
                self.assertIn("&lt;script&gt;",response.text)
                self.assertNotIn("<script>bad()",response.text)
                self.assertIn('id="panel"',response.text)
                self.assertIn("X-Dashboard-Results",response.vary)
            partial=app.test_client().get("/dashboard?year=2024",headers={"X-Dashboard-Results":"1"})
            self.assertEqual(partial.status_code,200)
            self.assertNotIn("<html",partial.text)
            self.assertIn("연도별 여행 추이",partial.text)
            for q in ("year=0","year=abc","trip_id=evil","calendar_only=yes","status=bad","sort=bad"):
                self.assertEqual(app.test_client().get("/dashboard?"+q).status_code,400,q)
        import pymysql
        with patch("app.get_connection",side_effect=pymysql.OperationalError("fixture")):
            response=app.test_client().get("/dashboard")
            self.assertEqual(response.status_code,503)
            self.assertIn("통계를 불러오지 못했습니다",response.text)

    def test_read_queries_use_active_trips_and_no_link_fanout(self):
        cursor=MagicMock()
        cursor.fetchall.return_value=[]
        data=load_dashboard(cursor)
        self.assertEqual(set(data),set(fixture()))
        queries=[call.args[0] for call in cursor.execute.call_args_list]
        self.assertEqual(len(queries),6)
        self.assertTrue(all(q.lstrip().startswith("SELECT") for q in queries))
        self.assertTrue(all("is_deleted = 0" in q for q in queries[-3:]))
        self.assertIn("EXISTS(SELECT 1 FROM trip_location_url",queries[-1])


if __name__ == '__main__':
    unittest.main()
