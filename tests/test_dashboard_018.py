import unittest
from datetime import date

from dashboard_018 import build_dashboard
from purpose_018 import DUPLICATE, INDEPENDENT
from calendar_view import build_month


def d(value):
    return date.fromisoformat(value) if value else None


def trip(ident, start, end, kind="TRIP", visible="Y"):
    return dict(id=ident, name=f"Trip {ident}", start=d(start), end=d(end), trip_type=kind, visible=visible)


def visit(ident, tid, start, end, kind="TRIP", city=True, score=None):
    return dict(visit_id=ident, trip_id=tid, id=10 if city else 1, country_id=1, start=d(start), end=d(end), purpose=kind,
                score=score, memo=None, has_link=False)


def data(trips, cities, countries=(), links=()):
    return dict(regions=[dict(id=1, name="Asia")], countries=[dict(id=1, name="Japan", en="Japan", region_id=1,
        legacy_status=None,pick_yn="Y",map_code="JPN")], cities=[dict(id=10,country_id=1,name="Tokyo",legacy_status=None,pick_yn="Y")],
        trips=trips, city_visits=cities, country_visits=countries, country_reviews=[], city_reviews=[
        dict(life_visit_id=a,ordinary_visit_id=b,state=s) for a,b,s in links])


class Dashboard018Tests(unittest.TestCase):
    def test_country_filter_preserves_union_independent_of_city_status(self):
        trips = [trip(1, "2024-01-01", "2024-01-02"), trip(2, "2024-02-01", "2024-02-02")]
        rows = data(trips, [visit(1, 1, "2024-01-01", None)],
                    [visit(2, 2, "2024-02-01", None, "WORK", city=False)])
        work = build_dashboard(rows, {"status": "WORK"})
        self.assertEqual(work["map_rows"][0]["count"], 2)
        self.assertEqual(work["country_count"], 1)
        self.assertEqual(work["city_count"], 0)
        leisure = build_dashboard(rows, {"status": "TRIP"})
        self.assertEqual(leisure["country_count"], 0)
        self.assertEqual(leisure["city_count"], 1)
        self.assertEqual(leisure["rankings"]["country"]["finite"], [])

    def test_life_day_inside_ordinary_range_is_priority_not_a_decision(self):
        trips = [trip(1, "2024-01-01", None, "LIFE"), trip(2, "2024-05-01", "2024-05-03")]
        rows = data(trips, [visit(1, 1, "2024-05-02", None, "LIFE"),
                            visit(2, 2, "2024-05-01", "2024-05-03")])
        result = build_dashboard(rows, {"year": 2024})
        self.assertEqual(result["unreviewed_queue"][0]["priority"], "C")
        self.assertEqual(result["years"][0]["valid_city_visits"], 2)

    def test_ac01(self):
        trips=[trip(1,"2015-01-01",None,"LIFE"),trip(2,"2015-05-02","2015-05-03"),trip(3,"2016-07-02","2016-07-03")]
        visits=[visit(1,1,"2015-05-02","2016-12-31","LIFE",score=10),
                visit(2,2,"2015-05-02","2015-05-03",score=7),visit(3,3,"2016-07-02","2016-07-03",score=9)]
        result=build_dashboard(data(trips,visits,links=[(1,2,DUPLICATE),(1,3,DUPLICATE)]),{"year":2016})
        self.assertEqual(result["years"][0]["valid_city_visits"],1)
        self.assertEqual(result["revisits"]["city"]["rate"],0)
        self.assertEqual(result["rankings"]["city"]["unlimited"][0]["count"],2)
        self.assertEqual(result["ratings"]["city"]["rated"],2)
        self.assertEqual(result["trip_count"],1)
        self.assertEqual(result["unreviewed_count"],0)

    def test_ac02(self):
        trips=[trip(1,"2020-01-01",None,"LIFE"),trip(2,"2020-05-01","2020-05-05")]
        visits=[visit(1,1,"2020-05-10",None,"LIFE"),visit(2,2,"2020-05-10",None)]
        result=build_dashboard(data(trips,visits,links=[(1,2,DUPLICATE)]),{"year":2020})
        self.assertEqual(result["years"][0]["valid_city_visits"],1)

    def test_ac03(self):
        trips=[trip(1,"2015-01-01",None,"LIFE"),trip(2,"2015-05-02","2015-05-03")]
        visits=[visit(1,1,None,None,"LIFE"),visit(2,2,"2015-05-02",None)]
        result=build_dashboard(data(trips,visits),{"year":2015})
        self.assertEqual(result["years"][0]["new_cities"],1)
        self.assertEqual(result["unresolved_first"]["city"],0)

    def test_ac05_change_review(self):
        trips=[trip(1,"2024-01-01",None,"LIFE"),trip(2,"2024-05-01","2024-05-03")]
        visits=[visit(1,1,"2024-04-28","2024-05-03","LIFE"),visit(2,2,"2024-05-01","2024-05-03")]
        for links,count,warning in [([],2,1),([(1,2,INDEPENDENT)],2,0),([(1,2,DUPLICATE)],1,0),([],2,1)]:
            result=build_dashboard(data(trips,visits,links=links),{"year":2024})
            self.assertEqual(result["years"][0]["valid_city_visits"],count)
            self.assertEqual(result["unreviewed_count"],warning)
        result=build_dashboard(data(trips[1:],visits[1:]),{})
        self.assertFalse(result["rankings"]["city"]["unlimited"])
        self.assertEqual(result["rankings"]["city"]["finite"][0]["count"],1)

    def test_country_union_mixed_and_pick(self):
        trips=[trip(1,"2020-01-01","2020-01-02")]
        cities=[visit(1,1,"2020-01-01","2020-01-02","WORK")]
        countries=[visit(2,1,"2020-01-01","2020-01-02",city=False)]
        result=build_dashboard(data(trips,cities,countries),{})
        self.assertEqual(result["rankings"]["country"]["finite"][0]["count"],1)
        self.assertEqual(result["map_rows"][0]["status"],"WORK")
        self.assertEqual(result["trip_count"],1)
        result=build_dashboard(data([],[]),{})
        self.assertEqual(result["map_rows"][0]["status"],"PICK")
        self.assertEqual(result["country_count"],0)

    def test_sentinel_and_life_calendar(self):
        trips=[trip(1,"1988-09-26",None,"LIFE")]
        result=build_dashboard(data(trips,[visit(1,1,"9999-12-31",None,"LIFE")]),{})
        self.assertFalse(result["year_options"])
        record=dict(trip_id=1,trip_name="Life",trip_type="LIFE",in_date=d("1988-09-26"),out_date=None,calendar_visible_yn="Y")
        city=dict(trip_id=1,country_id=1,location_id=10,location_in=d("2020-05-10"),location_out=d("9999-12-31"),purpose="LIFE")
        days,_=build_month([record],[],[city],5)
        self.assertEqual(len(days[10]),1)
        self.assertEqual(sum(map(len,days.values())),1)
        record["calendar_visible_yn"]="N"
        days,_=build_month([record],[],[city],5)
        self.assertFalse(sum(map(len,days.values())))


if __name__ == "__main__":
    unittest.main()
