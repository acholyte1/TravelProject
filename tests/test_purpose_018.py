import unittest
from datetime import date
from purpose_018 import (DUPLICATE, INDEPENDENT, UNREVIEWED, classify_parent, duplicate_ids,
                         effective_purpose, first_groups, map_code, normalize_visit, review_candidates, rollup, visit_events)


def d(s):
    return date.fromisoformat(s) if s else None


def row(ident, trip_id, start, end, purpose="TRIP", country=1, place=10):
    return dict(visit_id=ident, trip_id=trip_id, id=place, country_id=country, start=d(start), end=d(end), purpose=purpose)


def timed(ident, trip_id, start, end, kind="TRIP", ts=None, te=None):
    return normalize_visit(row(ident, trip_id, start, end, kind), dict(start=d(ts), end=d(te)))


class Purpose018Tests(unittest.TestCase):
    def test_purpose_priority_and_pick(self):
        self.assertEqual(effective_purpose("TRIP", None, "WORK"), "WORK")
        self.assertEqual(effective_purpose("TRIP", "LIFE", "WORK"), "LIFE")
        self.assertEqual(effective_purpose("TRIP", None, None), "TRIP")
        self.assertEqual(rollup(["WORK", "TRIP"], True), "WORK")
        self.assertEqual(rollup([], True), "PICK")
        self.assertIsNone(rollup([], False))

    def test_ac01_global_duplicate_before_year(self):
        visits = [timed(1, 1, "2015-05-02", "2016-12-31", "LIFE"),
                  timed(2, 2, "2015-05-02", "2015-05-03"), timed(3, 3, "2016-07-02", "2016-07-03")]
        links = {("location", 1, 2): DUPLICATE, ("location", 1, 3): DUPLICATE}
        suppression = duplicate_ids(review_candidates("location", visits, links))
        self.assertEqual(len(visit_events(visits, suppression, 2016)), 1)
        self.assertEqual(len(visit_events(visits, suppression, 2015)), 1)
        self.assertEqual(len(visit_events(visits, suppression)), 2)
        self.assertEqual(len(visit_events([visits[0]], suppression, 2016)), 1)

    def test_ac02_clamp_known_date_before_deduplication(self):
        ordinary = timed(2, 2, "2016-05-10", None, ts="2016-05-01", te="2016-05-05")
        life = timed(1, 1, "2016-05-10", None, "LIFE")
        self.assertEqual(ordinary["comparison"], (d("2016-05-10"), d("2016-05-10")))
        self.assertTrue(ordinary["contradictory"])
        candidates = review_candidates("location", [ordinary, life], {("location",1,2): DUPLICATE})
        self.assertEqual(len(visit_events([ordinary, life], duplicate_ids(candidates))), 1)

    def test_ac03_upper_bound_of_other_visit(self):
        life = timed(1,1,None,None,"LIFE",ts="2015-01-01")
        ordinary = timed(2,2,"2015-05-02",None)
        self.assertEqual(first_groups([life,ordinary])[10][0],2015)
        self.assertIsNone(first_groups([timed(1,1,None,None,"LIFE",ts="2014-01-01"),ordinary])[10][0])
        self.assertIsNone(first_groups([timed(1,1,None,None,"LIFE"),ordinary])[10][0])

    def test_ac05_candidates_never_auto_suppress(self):
        a = timed(1,1,"2024-04-28","2024-05-03","LIFE")
        b = timed(2,2,"2024-05-01","2024-05-03")
        for state, count in [(UNREVIEWED,2),(INDEPENDENT,2),(DUPLICATE,1)]:
            with self.subTest(state=state):
                candidates = review_candidates("location",[a,b],{("location",1,2):state})
                self.assertEqual(candidates[0]["priority"], "C")
                self.assertEqual(candidates[0]["state"],state)
                self.assertEqual(len(visit_events([a,b],duplicate_ids(candidates))),count)
        self.assertEqual(review_candidates("location",[a,b],{})[0]["state"],UNREVIEWED)
        partial = timed(3,3,"2024-05-02","2024-05-05")
        self.assertEqual(review_candidates("location",[a,partial],{})[0]["priority"],"B")

    def test_sentinel_not_a_year_and_no_name_mapping(self):
        visit = timed(1,1,"9999-12-31","9999-12-31","LIFE",ts="2010-01-01")
        self.assertFalse(visit["years"])
        for key in ("HKG", "MAC", "TWN", "VAT"):
            self.assertEqual(map_code(key),key)
        for bad in ("홍콩","hkg","ZZZ"):
            with self.assertRaises(ValueError): map_code(bad)

    def test_parent_backfill_only_unique_within_same_trip_and_country(self):
        city = row(1,1,"2024-01-02","2024-01-03","LIFE")
        x = row(10,1,"2024-01-01","2024-01-05")
        y = row(11,1,"2024-02-01","2024-02-05")
        self.assertEqual(classify_parent(city,[x,y]),(10,"contained"))
        self.assertEqual(classify_parent(city,[x,dict(x,visit_id=12)]),(None,"ambiguous"))
        self.assertEqual(classify_parent(city,[dict(x,trip_id=2),dict(x,country_id=2)]),(None,"unmatched"))
        self.assertEqual(classify_parent(city,[x,dict(y,start=None,end=None)]),(10,"contained"))
