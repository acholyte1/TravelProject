import unittest
from backend_connections import mock_connection
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

from pathlib import Path
from dashboard import percent
from dashboard_018 import build_dashboard, load_dashboard
from app import app


def day(text):
    return date.fromisoformat(text) if text else None


def master(ident, name, region, status="TRIP", unlimited="N", en=None):
    return dict(id=ident, name=name, en=en or name, region_id=region, legacy_status=status if status=="TRIP" else None, pick_yn="Y" if status=="WANT" else "N")


def city(ident, name, country, status="TRIP", unlimited="N"):
    return dict(id=ident, name=name, country_id=country, legacy_status=status if status=="TRIP" else None, pick_yn="Y" if status=="WANT" else "N")


def trip(ident, start, end, visible="Y", name=None, *, kind="TRIP"):
    return dict(id=ident, trip_type=kind, name=name or f"여행 {ident}", start=day(start), end=day(end), visible=visible)


def visit(ident, trip_id, place_id, country_id, start, end, score=None, *, kind="TRIP", **kwargs):
    return dict(purpose=kind, visit_id=ident, trip_id=trip_id, id=place_id, country_id=country_id,
                start=day(start), end=day(end), score=score, **kwargs)


def fixture():
    return dict(
        country_reviews=[], city_reviews=[],
        regions=[dict(id=1, name="아시아"), dict(id=2, name="유럽")],
        countries=[master(1,"대한민국",1,"STAY","Y","Korea Republic"),
                   master(2,"일본",1), master(3,"벨기에",2,"STAY"),
                   master(4,"그리스",2,"WANT"), master(5,"미분류",None,"WANT")],
        cities=[city(11,"서울",1,"STAY","Y"),city(21,"도쿄",2),city(31,"브뤼셀",3,"STAY"),
                city(41,"아테네",4,"WANT")],
        trips=[trip(1,"2023-12-30","2024-01-03"),trip(2,"2024-03-01","2024-03-04"),
               trip(3,"2024-03-03","2024-03-05", kind="WORK"),trip(4,"2024-06-01","2024-06-01"),
               trip(5,"1990-01-01","2025-01-01","N","인생", kind="LIFE"),trip(6,"2025-01-01",None)],
        country_visits=[
            visit(1,1,2,2,"2023-12-30","2024-01-03",8),
            visit(2,1,2,2,"2024-01-01","2024-01-02",9),
            visit(3,2,2,2,"2024-03-01","2024-03-04",10),
            visit(4,3,3,3,"2024-03-03","2024-03-05", kind="WORK"),
            visit(5,4,1,1,"2024-06-01","2024-06-01",5, kind="LIFE"),
            visit(6,5,1,1,"1990-01-01","2025-01-01",5, kind="LIFE"),
        ],
        city_visits=[
            visit(1,1,21,2,"2023-12-30","2024-01-03",8,memo="  기록 ",has_link=1),
            visit(2,1,21,2,"2024-01-01","2024-01-02",None,memo="  ",has_link=0),
            visit(3,2,21,2,"2024-03-01","2024-03-04",9,memo=None,has_link=1),
            visit(4,3,31,3,"2024-03-03","2024-03-05",9,memo=None,has_link=0, kind="WORK"),
            visit(5,4,11,1,"2024-06-01","2024-06-01",5,memo=None,has_link=0, kind="LIFE"),
        ],
    )


class DashboardTests(unittest.TestCase):
    def test_open_ended_visits_preserve_normal_trip_metrics(self):
        data = fixture()
        baseline = build_dashboard(data, {})
        data["trips"].append(trip(80, "1988-03-02", "9999-12-31", kind="LIFE"))
        data["country_visits"].append(visit(80, 80, 2, 2, "2012-01-01", "9999-12-31", 7, kind="LIFE"))
        data["city_visits"].append(visit(81, 80, 21, 2, "2012-12-31", "2013-01-02", 9,
                                         memo="기록", has_link=1, kind="LIFE"))
        result = build_dashboard(data, {})
        for key in ("trip_count", "total_days", "incomplete", "monthly", "durations",
                    "highlights", "gap", "streak"):
            self.assertEqual(result[key], baseline[key], key)
        self.assertEqual(result["year_options"], [2025, 2024, 2023, 2013, 2012])
        self.assertEqual(result["years"][-1]["year"], 2025)
        selected = build_dashboard(data, {"year": 2012})
        self.assertEqual((selected["trip_count"], selected["total_days"]), (0, 0))
        self.assertEqual([v["count"] for v in selected["completeness"]], [1, 1, 1, 1])
        self.assertEqual(selected["ratings"]["city"]["average"], 9)
        self.assertEqual(selected["years"][0], dict(year=2012, count=0, days=0, countries=1,
                                                    cities=1, new_countries=1, new_cities=1, valid_country_visits=1, valid_city_visits=1))
        self.assertEqual(build_dashboard(data, {"year": 2013})["country_count"], 1)

    def test_multiple_open_ended_records_and_missing_dates(self):
        data = fixture()
        data["trips"] = [trip(70, None, "9999-12-31", "N", kind="LIFE"), trip(71, "1990-01-01", "9999-12-31", "N", kind="LIFE")]
        data["country_visits"] = [visit(1, 70, 2, 2, None, None, 6, kind="LIFE"),
                                  visit(2, 71, 2, 2, None, "2019-03-01", 8, kind="LIFE")]
        data["city_visits"] = [visit(1, 70, 21, 2, "2018-05-01", None, kind="LIFE"),
                               visit(2, 70, 21, 2, "2019-06-01", None, kind="LIFE"),
                               visit(3, 71, 31, 3, None, None, 9, memo="보존", has_link=1, kind="LIFE")]
        self.assertEqual(build_dashboard(data, {})["year_options"], [])
        result = build_dashboard(data, {"calendar_only": False})
        self.assertEqual(result["year_options"], [2019, 2018])
        self.assertEqual(result["trip_count"], 0)
        self.assertEqual(result["years"][-1]["new_countries"], 0)
        self.assertEqual(result["unresolved_first"], {"country": 2, "city": 1})
        self.assertEqual(result["years"][0]["new_cities"], 1)
        self.assertEqual(result["unresolved_years"], {"country": 2, "city": 1})
        self.assertEqual(result["revisits"]["country"]["count"], 1)
        self.assertEqual(result["revisits"]["city"]["count"], 1)
        self.assertEqual(result["revisits"]["city"]["total"], 1)
        self.assertEqual(result["ratings"]["country"]["total"], 2)
        self.assertEqual(result["city_count"], 2)
        self.assertEqual(result["completeness"][1]["count"], 1)
        only = build_dashboard(data, {"calendar_only": False, "year": 2019})
        self.assertEqual(only["city_count"], 1)
        self.assertEqual(only["ratings"]["country"]["total"], 1)
        self.assertIsNone(build_dashboard(data, {"year": 2019})["selected_year"])

    def test_unknown_open_visit_can_precede_known_arrival(self):
        data = fixture()
        data["trips"].append(trip(70, "1988-01-01", "9999-12-31", "N", kind="LIFE"))
        data["city_visits"].append(visit(70, 70, 21, 2, None, None, kind="LIFE"))
        selected = {"calendar_only": False, "year": 2023}
        result = build_dashboard(data, selected)
        self.assertEqual(result["years"][0]["new_cities"], 0)
        self.assertEqual(result["unresolved_first"]["city"], 1)
        self.assertEqual(result["revisits"]["city"]["count"], 0)
        self.assertEqual(build_dashboard(data, {})["years"][0]["new_cities"], 1)
        data["trips"][-1]["start"] = day("2024-01-01")
        result = build_dashboard(data, selected)
        self.assertEqual(result["years"][0]["new_cities"], 1)
        self.assertEqual(result["unresolved_first"]["city"], 0)

    def test_open_end_only_is_not_an_exact_arrival(self):
        data = fixture()
        data["trips"] = [trip(70, "2015-12-01", "9999-12-31", kind="LIFE")]
        data["city_visits"] = []
        data["country_visits"] = [visit(70, 70, 2, 2, None, "2016-01-02", kind="LIFE")]
        result = build_dashboard(data, {})
        self.assertEqual(result["year_options"], [2016])
        self.assertEqual(result["years"][0]["new_countries"], 0)
        self.assertEqual(result["unresolved_first"]["country"], 1)
        data["trips"][0]["start"] = day("2016-01-01")
        self.assertEqual(build_dashboard(data, {})["years"][0]["new_countries"], 1)

    def test_overlap_affects_revisits_only(self):
        data = fixture()
        data["trips"] = [trip(1, "2015-05-01", "2015-05-05"), trip(70, None, "9999-12-31", kind="LIFE")]
        data["city_visits"] = [visit(1, 1, 21, 2, None, None),
                               visit(2, 70, 21, 2, "2015-05-02", None, 8, memo="ok", kind="LIFE")]
        data["country_visits"] = [visit(1, 1, 2, 2, "2015-05-02", "2015-05-03"),
                                  visit(2, 70, 2, 2, "2015-05-02", None, 9, kind="LIFE")]
        with self.subTest(scenario="open"):
            result = build_dashboard(data, {})
            for kind in ("country", "city"):
                self.assertEqual(result["revisits"][kind]["count"], 1)
                self.assertEqual(result["rankings"][kind]["unlimited"][0]["count"], 2)
                self.assertEqual(result["ratings"][kind]["total"], 2)
            self.assertEqual(result["completeness"][0]["count"], 1)
        with self.subTest(scenario="confirmed"):
            for key in ("country_reviews", "city_reviews"):
                data[key] = [dict(life_visit_id=2, ordinary_visit_id=1, state="confirmed_duplicate")]
            confirmed = build_dashboard(data, {})
            for kind in ("country", "city"):
                self.assertEqual(confirmed["revisits"][kind]["count"], 0)
                self.assertEqual(confirmed["ratings"][kind]["total"], 2)
        with self.subTest(scenario="dates"):
            def events():
                stats = build_dashboard(data, {})
                return stats["rankings"]["city"]["unlimited"][0]["revisit_events"]

            self.assertEqual(events(), 1)
            for i in (3, 4):
                data["city_visits"].append(visit(i, 70, 21, 2, "2015-05-05", None, kind="LIFE"))
                self.assertEqual(events(), 2)  # boundary day once, even with two rows
            before = events()
            self.assertEqual(build_dashboard(data, {})["revisits"]["city"], dict(count=1,total=1,rate=100.0))
            data["city_visits"].append(visit(5, 70, 21, 2, "2015-05-06", None, kind="LIFE"))
            self.assertEqual(events(), before + 1)
            self.assertEqual(events(), 3)
            self.assertEqual(build_dashboard(data, {"trip_id": [70]})["revisits"]["city"]["count"], 1)

    def test_sentinel_visit_dates_never_expand_years(self):
        data = fixture()
        data["trips"].append(trip(70, "1988-01-01", "9999-12-31", kind="LIFE"))
        data["country_visits"][0]["end"] = date.max
        data["city_visits"].append(visit(70, 70, 21, 2, "9999-12-31", "9999-12-31", kind="LIFE"))
        result = build_dashboard(data, {})
        self.assertEqual(result["year_options"], [2025, 2024, 2023])
        self.assertEqual(len(result["years"]), 3)
        self.assertEqual(result["unresolved_years"]["city"], 1)
        self.assertEqual(data["country_visits"][0]["end"], date.max)

    def test_error_keeps_requested_year(self):
        import pymysql
        with mock_connection(side_effect=pymysql.OperationalError("fixture")):
            response = app.test_client().get("/dashboard?year=2015")
        self.assertEqual(response.status_code, 503)
        self.assertIn('value="2015" selected', response.text)

    def test_counts_ratings_and_status_independent(self):
        result=build_dashboard(fixture(),{})
        self.assertEqual(result["trip_count"],5)
        self.assertEqual(result["hidden_count"],1)
        self.assertEqual(result["total_days"],9)
        self.assertEqual(result["incomplete"],1)
        self.assertEqual(result["country_count"],3)
        self.assertEqual({r["code"]:r["countries"] for r in result["status_counts"]},dict(TRIP=1,WORK=1,LIFE=1,PICK=2))
        self.assertEqual(result["rankings"]["country"]["finite"][0]["count"],2)
        self.assertEqual(result["rankings"]["country"]["finite"][0]["avg"],Decimal(9))
        self.assertEqual(result["rankings"]["country"]["unlimited"][0]["count"],1)
        self.assertEqual(result["ratings"]["country"]["rated"],4)
        self.assertEqual(result["ratings"]["country"]["unrated"],1)
        self.assertEqual(result["completeness"][1]["count"],2)
        self.assertEqual(result["revisits"]["country"]["rate"],33.3)
        self.assertEqual(result["streak"],3)
        self.assertEqual(result["gap"]["days"],213)

    def test_year_boundary_and_first_ever(self):
        result=build_dashboard(fixture(),{"year":2024})
        self.assertEqual(result["total_days"],7)
        self.assertEqual(result["trip_count"],4)
        y=result["years"][0]
        self.assertEqual(y["count"],3)
        self.assertEqual(y["countries"],3)
        self.assertEqual(y["new_countries"],2)
        self.assertEqual((y["valid_country_visits"], y["valid_city_visits"]), (4,4))
        self.assertEqual(result["status_counts"][-1]["countries"],0)
        self.assertEqual(build_dashboard(fixture(),{"year":2025})["trip_count"],1)

    def test_domestic_and_wishlist(self):
        result=build_dashboard(fixture(),{"exclude_domestic":True})
        self.assertEqual(result["trip_count"],4)
        self.assertEqual(result["unknown_destination_count"],1)
        self.assertEqual(result["country_count"],2)
        self.assertEqual(result["status_counts"][1]["countries"],1)
        self.assertEqual(result["status_counts"][3]["countries"],2)
        self.assertFalse(result["rankings"]["country"]["unlimited"])
        want=build_dashboard(fixture(),{"status":"PICK"})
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
        data = fixture()
        data["trips"][4]["trip_type"] = "TRIP"
        data["country_visits"][5]["purpose"] = "TRIP"
        result=build_dashboard(data,{"calendar_only":False})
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
        with mock_connection(return_value=MagicMock()), patch("repositories.stats.load_dashboard",return_value=fixture()):
            data=fixture()
            data["trips"][0]["name"]="<script>bad()</script>"
            with patch("repositories.stats.load_dashboard",return_value=data):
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
        with mock_connection(side_effect=pymysql.OperationalError("fixture")):
            response=app.test_client().get("/dashboard")
            self.assertEqual(response.status_code,503)
            self.assertIn("통계를 불러오지 못했습니다",response.text)

    def test_first_visit_detailed_filter_same_year(self):
        data = fixture()
        data["trips"] = [trip(1,"2024-01-01","2024-01-03"),trip(2,"2024-03-01","2024-03-04")]
        data["country_visits"] = [visit(1,1,2,2,"2024-01-01","2024-01-03"),
                                  visit(2,2,2,2,"2024-03-01","2024-03-04")]
        data["city_visits"] = [visit(1,1,21,2,"2024-01-01","2024-01-03"),
                               visit(2,2,21,2,"2024-03-01","2024-03-04")]
        for filters in ({}, {"trip_id":[1]}, {"trip_id":[1,2]}, {"year":2024,"trip_id":[1]}):
            y=build_dashboard(data,filters)["years"][0]
            self.assertEqual((y["new_countries"],y["new_cities"]),(1,1),filters)
        for filters in ({"trip_id":[2]}, {"trip_id":[2],"location_id":[21]}, {"year":2024,"trip_id":[2]}):
            y=build_dashboard(data,filters)["years"][0]
            self.assertEqual((y["new_countries"],y["new_cities"]),(0,0),filters)
            self.assertEqual((y["countries"],y["cities"]),(1,1))

    def test_missing_visit_dates_with_same_year_trip(self):
        data=fixture()
        data["trips"]=[trip(1,"2020-01-01","2020-01-10"),trip(2,"2024-03-01","2024-03-04")]
        data["country_visits"]=[visit(1,1,2,2,None,None),visit(2,2,2,2,"2024-03-01","2024-03-04")]
        data["city_visits"]=[visit(1,1,21,2,None,None),visit(2,2,21,2,"2024-03-01","2024-03-04")]
        result=build_dashboard(data,{"year":2020,"country_id":[2]})
        y=result["years"][0]
        self.assertEqual((result["trip_count"],result["total_days"]),(1,9))
        self.assertEqual((y["countries"],y["cities"],y["new_countries"],y["new_cities"]),(1,1,1,1))
        self.assertEqual(result["inferred_years"],{"country":1,"city":1})
        self.assertIsNone(result["rankings"]["country"]["finite"][0]["latest"])
        self.assertIsNone(data["country_visits"][0]["start"])
        y=build_dashboard(data,{"year":2024})["years"][0]
        self.assertEqual((y["new_countries"],y["new_cities"]),(0,0))

    def test_ambiguous_cross_year_and_first_visit(self):
        data=fixture()
        data["trips"]=[trip(1,"2023-12-28","2024-01-04"),trip(2,"2024-03-01","2024-03-04")]
        data["country_visits"]=[visit(1,1,2,2,None,None),visit(2,2,2,2,"2024-03-01","2024-03-04")]
        data["city_visits"]=[visit(1,1,21,2,None,None),visit(2,2,21,2,"2024-03-01","2024-03-04")]
        result=build_dashboard(data,{"year":2023})
        self.assertEqual(result["trip_count"],1)
        self.assertEqual(result["years"][0]["countries"],0)
        self.assertEqual(result["unresolved_years"],{"country":1,"city":1})
        result=build_dashboard(data,{"year":2024})
        self.assertEqual((result["years"][0]["new_countries"],result["years"][0]["new_cities"]),(0,0))
        # Q1 알려진 제품 결함 재현. 날짜 미상 연말 여행 뒤 3월 재방문만 보이는
        # 2024 요약에 국가·도시 불확실 표시가 남는다. 수정 시 선택 범위로 좁히고
        # 정상 기대 0/0으로 복원한다. 아래 여행 선택별 정상 정책과 구분한다.
        with self.subTest(known_defect="Q1"):
            self.assertEqual(result["unresolved_first"], {"country": 1, "city": 1})
        later=build_dashboard(data,{"trip_id":[2]})
        self.assertEqual(later["unresolved_first"],{"country":0,"city":0})
        self.assertEqual((later["years"][0]["new_countries"],later["years"][0]["new_cities"]),(0,0))
        earlier=build_dashboard(data,{"trip_id":[1]})
        self.assertEqual(earlier["unresolved_first"],{"country":1,"city":1})
        all_time=build_dashboard(data,{})
        self.assertEqual(all_time["unresolved_first"],{"country":1,"city":1})
        self.assertEqual(all_time["country_count"],1)
        self.assertEqual(all_time["rankings"]["country"]["finite"][0]["count"],2)

    def test_uncertain_order_within_same_year(self):
        data=fixture()
        data["trips"]=[trip(1,"2024-01-01","2024-01-10"),trip(2,"2024-01-05","2024-01-08")]
        data["country_visits"]=[visit(1,1,2,2,None,None),visit(2,2,2,2,"2024-01-05","2024-01-08")]
        data["city_visits"]=[]
        self.assertEqual(build_dashboard(data,{})["years"][0]["new_countries"],1)
        subset=build_dashboard(data,{"trip_id":[2]})
        self.assertEqual(subset["years"][0]["new_countries"],0)
        self.assertEqual(subset["unresolved_first"]["country"],1)

    def test_continent_union_status_and_actual_visits(self):
        data=fixture()
        data["countries"][2]["legacy_status"]=None
        data["countries"][3]["legacy_status"]="TRIP"
        result=build_dashboard(data,{})
        europe=next(r for r in result["region_rows"] if r["name"]=="유럽")
        self.assertEqual((europe["visited"],europe["total"]),(2,2))
        result=build_dashboard(data,{"year":2024})
        europe=next(r for r in result["region_rows"] if r["name"]=="유럽")
        self.assertEqual(europe["visited"],1)
        result=build_dashboard(data,{"status":"TRIP"})
        europe=next(r for r in result["region_rows"] if r["name"]=="유럽")
        self.assertEqual(europe["visited"],1)

    def test_gap_respects_departure_without_end_and_overlaps(self):
        data=fixture()
        data["trips"]=[trip(1,"2022-01-01","2022-01-03"),trip(2,"2023-08-01",None),
                       trip(3,"2024-01-01","2024-01-03")]
        data["country_visits"]=[]
        data["city_visits"]=[]
        result=build_dashboard(data,{})
        self.assertEqual(result["gap"]["days"],(day("2023-08-01")-day("2022-01-03")).days-1)
        self.assertEqual(result["gap"]["after"]["id"],2)
        self.assertEqual(result["incomplete"],1)
        self.assertEqual(result["total_days"],4)

    def test_gap_respects_return_without_start(self):
        data=fixture()
        data["trips"]=[trip(1,"2020-01-01","2020-01-05"),
                       trip(2,None,"2021-06-05"),
                       trip(3,"2023-01-01","2023-01-03"),
                       trip(4,None,None)]
        data["country_visits"]=[]
        data["city_visits"]=[]
        result=build_dashboard(data,{})
        self.assertEqual(result["gap"]["days"],(day("2023-01-01")-day("2021-06-05")).days-1)
        self.assertEqual((result["gap"]["before"]["id"],result["gap"]["after"]["id"]),(2,3))
        self.assertEqual(result["total_days"],6)
        self.assertEqual(result["incomplete"],2)
        # A return-only record inside a complete interval does not split it.
        data["trips"].append(trip(5,"2021-06-01","2021-06-10"))
        result=build_dashboard(data,{})
        self.assertEqual(result["gap"]["days"],(day("2023-01-01")-day("2021-06-10")).days-1)
        self.assertEqual(result["gap"]["before"]["id"],5)

    def test_domestic_only_vs_mixed_and_unknown(self):
        data=fixture()
        data["trips"]=[trip(1,"2024-01-01","2024-01-02"),trip(2,"2024-02-01","2024-02-02"),
                       trip(3,"2024-03-01","2024-03-02")]
        data["country_visits"]=[visit(1,2,1,1,"2024-02-01","2024-02-02"),
                                visit(2,2,2,2,"2024-02-01","2024-02-02")]
        data["city_visits"]=[visit(1,1,11,1,"2024-01-01","2024-01-02")]
        result=build_dashboard(data,{"exclude_domestic":True})
        self.assertEqual((result["trip_count"],result["country_count"],result["city_count"]),(2,1,0))
        self.assertEqual(result["unknown_destination_count"],1)
        result=build_dashboard(data,{"exclude_domestic":True,"country_id":[2]})
        # Q2 알려진 제품 결함 재현. 국내 제외 + 국가 2 선택 시 제외된 미등록
        # 여행까지 안내에 포함한다. 수정 시 필터 후 집계하여 안내 0을 검증한다.
        self.assertEqual(result["trip_count"], 1)
        with self.subTest(known_defect="Q2"):
            self.assertEqual(result["unknown_destination_count"], 1)
        selected = build_dashboard(data, {"exclude_domestic": True, "country_id": [2], "trip_id": [2]})
        self.assertEqual((selected["trip_count"], selected["unknown_destination_count"]), (1, 0))

    def test_percentage_half_up(self):
        self.assertEqual(percent(1,16),6.3)
        self.assertEqual(percent(1,8),12.5)
        self.assertEqual(percent(0,1),0.0)
        self.assertIsNone(percent(0,0))

    def test_hidden_selection_notice_and_scope_sql(self):
        with mock_connection(return_value=MagicMock()), patch("repositories.stats.load_dashboard",return_value=fixture()):
            response=app.test_client().get("/dashboard?trip_id=5")
            self.assertIn("선택한 숨김 여행 1건",response.text)
            response=app.test_client().get("/dashboard?trip_id=5&calendar_only=0")
            self.assertNotIn("선택한 숨김 여행",response.text)
        for scope, expected in (("dashboard",True),("calendar",False),("",False)):
            conn=MagicMock()
            cursor=conn.cursor.return_value.__enter__.return_value
            cursor.fetchall.side_effect=[[],[],[],[],[]]
            with mock_connection(return_value=conn):
                response=app.test_client().get("/api/travel/options?scope="+scope)
                self.assertEqual(response.status_code,200)
            sql=cursor.execute.call_args_list[0].args[0]
            self.assertEqual("만년달력 숨김" in sql,expected)
            self.assertEqual("AND t.calendar_visible_yn = 'Y'" in sql,scope=="calendar")

    def test_read_queries_use_active_trips_and_no_link_fanout(self):
        cursor=MagicMock()
        cursor.fetchall.return_value=[]
        data=load_dashboard(cursor)
        self.assertEqual(set(data),set(fixture()))
        queries=[call.args[0] for call in cursor.execute.call_args_list]
        self.assertEqual(len(queries),8)
        self.assertTrue(all(q.lstrip().startswith("SELECT") for q in queries))
        by_key = dict(zip(data, queries))
        self.assertIn("is_deleted=0", by_key["trips"])
        views = (Path(__file__).parents[1]/"migrations/018_summary_views.sql").read_text(encoding="utf8")
        for key, kind in (("country","country"), ("city","location")):
            view = f"trip_{kind}_purpose_view"
            self.assertIn(view, by_key[key+"_visits"])
            self.assertIn("is_deleted=0", views.split(view,1)[1].split(";")[0].replace(" ", ""))
            self.assertIn(f"trip_{kind}_review", by_key[key+"_reviews"])
        self.assertIn("EXISTS(SELECT 1 FROM trip_location_url",by_key["city_visits"])


if __name__ == '__main__':
    unittest.main()
