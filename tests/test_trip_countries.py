import unittest
from datetime import date
from unittest.mock import patch

from app import app, group_trip_cities, timeline_order, visit_period_conflicts


class FakeCursor:
    def __init__(self, fetchone_results=None, fetchall_results=None):
        self.fetchone_results = list(fetchone_results or [])
        self.fetchall_results = list(fetchall_results or [])
        self.executions = []
        self.lastrowid = None
        self.parents = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type is None and (self.fetchone_results or self.fetchall_results):
            raise AssertionError(("Unused responses", self.fetchone_results, self.fetchall_results))
        return False

    def execute(self, query, params=None):
        sql = " ".join(query.split())
        self.executions.append((sql, params))
        if sql.startswith(("INSERT INTO trip_country_list", "INSERT INTO trip_location_list")):
            self.lastrowid = 91

    def binding(self, prefix):
        rows = [p for sql,p in self.executions if sql.startswith(prefix)]
        if len(rows) != 1:
            raise AssertionError((prefix, self.executions))
        return rows[0]

    def fetchone(self):
        if not self.fetchone_results:
            raise AssertionError(("Unexpected fetchone", self.executions[-1]))
        return self.fetchone_results.pop(0)

    def fetchall(self):
        sql, params = self.executions[-1]
        if "trip_country_id AS visit_id, trip_id" in sql and self.parents:
            return self.parents
        if sql.startswith(("SELECT country_id FROM country_list WHERE country_id=%s FOR UPDATE",
                           "SELECT location_id FROM location_list WHERE location_id=%s FOR UPDATE")):
            return [{sql.split()[1]: params[0]}]
        if self.fetchall_results:
            rows = self.fetchall_results.pop(0)
            if rows and "period_start" in rows[0] and "AS period_start" not in sql:
                raise AssertionError(("Misplaced period response", sql))
            return rows
        # Only these lookups have empty defaults in the route fixture.
        if sql.startswith((
            "SELECT region_id AS id,", "SELECT country_id AS id,", "SELECT location_id AS id,",
            "SELECT trip_id AS id,", "SELECT v.trip_country_id AS visit_id,",
            "SELECT v.trip_location_id AS visit_id,", "SELECT life_visit_id,ordinary_visit_id,state FROM trip_",
            "SELECT u.trip_location_id,", "SELECT trip_url_id AS id,", "SELECT l.country_id,",
            "SELECT tc.trip_country_id,", "SELECT tl.trip_location_id,", "SELECT location_id AS target,",
            "SELECT in_date AS period_start,", "SELECT location_in AS period_start,",
            "SELECT trip_location_id FROM trip_location_list WHERE trip_country_id=",
            "SELECT trip_country_id AS visit_id,", "SELECT DISTINCT country_id AS target",
            "SELECT DISTINCT location_id AS target",
        )):
            return []
        raise AssertionError(("Unexpected fetchall", sql))


class FakeConnection:
    def __init__(self, cursor):
        self.test_cursor = cursor
        self.committed = False
        self.rolled_back = False
        self.closed = False

    def cursor(self, *args, **kwargs):
        return self.test_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


class TripCountryRoutesTest(unittest.TestCase):
    def test_city_period_boundaries(self):
        from app import outside_country_period
        first, last = date(2026, 6, 2), date(2026, 6, 4)
        self.assertFalse(outside_country_period(first, last, first, last))
        self.assertFalse(outside_country_period(first, first, first, first))
        self.assertFalse(outside_country_period(first, last, None, None))
        self.assertFalse(outside_country_period(None, None, first, last))
        self.assertTrue(outside_country_period(last, None, None, first))
        self.assertTrue(outside_country_period(None, first, last, None))

    @patch.dict(app.config, TRAVEL_018_ENABLED=True)
    def test_city_rejects_outside_explicit_or_automatic_visit(self):
        parent = dict(visit_id=4, trip_id=7, country_id=3,
                      start=date(2026, 6, 2), end=date(2026, 6, 4))
        for choice in ("4", "auto"):
            conn = FakeConnection(FakeCursor([self.trip, parent], [[parent]]))
            with patch("app.get_connection", return_value=conn):
                result = self.client.post("/trips/7/countries/3/locations",
                    headers={"X-Trip-Detail": "1"}, data=dict(action="add",
                    location_id="8", trip_country_id=choice, location_in="2026-06-05"))
            self.assertEqual(result.status_code, 422)
            self.assertIn("국가 방문 기간", result.json["error"])
            self.assertFalse(conn.committed)

    @patch.dict(app.config, TRAVEL_018_ENABLED=True)
    @patch("app.lock_018_destinations")
    def test_country_cannot_exclude_child_date(self, lock):
        original = dict(target_id=3, visit_purpose=None, in_date=date(2026, 6, 1),
                        out_date=date(2026, 6, 5))
        child = dict(target=8, location_in=None, location_out=date(2026, 6, 5))
        conn = FakeConnection(FakeCursor([self.trip, original, {"country_id": 3}], [[], [child]]))
        with patch("app.get_connection", return_value=conn):
            result = self.client.post("/trips/7", headers={"X-Trip-Detail": "1"},
                data=dict(action="edit", country_id="3", trip_country_id="4",
                          in_date="2026-06-01", out_date="2026-06-04"))
        self.assertEqual(result.status_code, 422)
        self.assertIn("도시 일정", result.json["error"])
        self.assertTrue(conn.rolled_back)
        self.assertFalse(conn.committed)

    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.trip = {
            "trip_id": 7,
            "trip_name": "Summer Trip",
            "trip_memo": "First memo",
            "in_date": date(2026, 6, 1),
            "out_date": date(2026, 6, 10),
            "stayed_day": 9,
        }

    def test_detail_shows_trip_and_joined_country_list(self):
        cursor = FakeCursor(
            fetchone_results=[self.trip],
            fetchall_results=[
                [{"country_id": 3, "country_name": "Korea"}],
                [
                    {
                        "trip_country_id": 11,
                        "country_id": 3,
                        "country_name": "Korea",
                        "in_date": date(2026, 6, 1),
                        "out_date": date(2026, 6, 5),
                        "stayed_day": 4,
                    }
                ],
            ],
        )
        connection = FakeConnection(cursor)

        with patch("app.get_connection", return_value=connection):
            response = self.client.get("/trips/7")

        query, params = cursor.executions[2]
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Summer Trip", response.data)
        self.assertIn(b"First memo", response.data)
        self.assertIn(b"Korea", response.data)
        self.assertIn(b"/trips/7/countries/3/locations", response.data)
        self.assertIn("FROM trip_country_list tc", query)
        self.assertIn("INNER JOIN country_list c", query)
        self.assertEqual(params, (7,))

    def test_repeat_visits_group_by_dates_and_keep_unknown_cities_once(self):
        def day(n):
            return date(2026, 6, n) if n else None

        visits = [
            dict(trip_country_id=key, country_id=3, country_name="Korea",
                 in_date=day(start), out_date=day(end))
            for key, start, end in [(10, 1, 3), (12, 6, 9)]
        ]
        cities = [
            dict(trip_location_id=key, location_id=loc, country_id=3, country_name="Korea",
                 location_name=name, location_in=day(start), location_out=day(end))
            for key, loc, name, start, end in [
                (40, 2, "Seoul", 2, 3), (41, 3, "Busan", 3, 7),
                (42, 2, "Seoul", 6, 7), (43, 4, "Incheon", None, None),
            ]
        ]
        with self.subTest(scenario="candidate"):
            from purpose_018 import classify_parent
            parents = [dict(trip_id=7, country_id=3, visit_id=v["trip_country_id"],
                            start=v["in_date"], end=v["out_date"]) for v in visits]
            for city, expected in zip(cities, (10, None, 12, None)):
                candidate = dict(trip_id=7, country_id=3, start=city["location_in"], end=city["location_out"])
                self.assertEqual(classify_parent(candidate, parents)[0], expected)
                city["trip_country_id"] = expected
        with self.subTest(scenario="stored"):
            cursor = FakeCursor([self.trip], [[], visits, cities, []])
            with patch("app.get_connection", return_value=FakeConnection(cursor)):
                html = self.client.get("/trips/7").text
            first, second, pending = html.split("</details>")
            self.assertIn('data-key="40"', first)
            self.assertIn('data-key="42"', second)
            self.assertIn("방문 회차 미확정", pending)
            self.assertIn("Busan", pending)
            self.assertIn("Incheon", pending)
            self.assertEqual(html.count('data-open="city"'), 4)
            self.assertIn("1개국", html)
            self.assertIn("3개 도시", html)
            self.assertEqual(html.count("9박 10일"), 1)
            self.assertIn("ORDER BY tc.in_date IS NULL, tc.in_date", cursor.executions[2][0])
            self.assertIn("ORDER BY tl.location_in IS NULL, tl.location_in", cursor.executions[3][0])

    def test_modal_city_rejects_mismatched_country(self):
        conn = FakeConnection(FakeCursor([self.trip, {"country_id": 3}, None]))
        with patch("app.get_connection", return_value=conn):
            result = self.client.post("/trips/7/countries/3/locations",
                                      headers={"X-Trip-Detail": "1"},
                                      data={"action": "add", "location_id": "4"})
        self.assertEqual(result.status_code, 422)
        self.assertIn("선택한 국가", result.json["error"])
        self.assertFalse(conn.committed)

    def test_modal_trip_edit_keeps_calendar_opt_out(self):
        cursor = FakeCursor([self.trip])
        conn = FakeConnection(cursor)
        with patch("app.get_connection", return_value=conn):
            response = self.client.post("/trips/7/edit?modal=edit",
                                        headers={"X-Trip-Detail": "1"},
                                        data={"trip_name": "Updated", "trip_memo": "Notes",
                                              "in_date": "2026-06-01", "out_date": "2026-06-10"})
        self.assertEqual(response.json, {"saved": True})
        self.assertEqual(cursor.binding("UPDATE trip_list SET trip_name")[-3:], ("N", "TRIP", 7))
        self.assertTrue(conn.committed)

    def test_modal_country_commits_before_success(self):
        conn = FakeConnection(FakeCursor([self.trip, {"country_id": 3}]))
        with patch("app.get_connection", return_value=conn):
            result = self.client.post("/trips/7", headers={"X-Trip-Detail": "1"},
                                      data={"action": "add", "country_id": "3"})
        self.assertTrue(conn.committed)
        self.assertEqual(result.json, {"saved": True})

    def test_country_retry_retains_dates_and_selection(self):
        cursor = FakeCursor([self.trip], [[{"country_id": 3, "country_name": "Korea"}]])
        with patch("app.get_connection", return_value=FakeConnection(cursor)):
            html = self.client.post("/trips/7", data={
                "action": "add", "country_id": "3", "in_date": "2026-06-10",
                "out_date": "2026-06-01",
            }).text
        self.assertIn("data-retry", html)
        self.assertIn('value="3" selected', html)
        self.assertIn('value="2026-06-10"', html)

    def test_detail_adds_country_and_calculates_stayed_day(self):
        cursor = FakeCursor(fetchone_results=[self.trip, {"country_id": 3}])
        connection = FakeConnection(cursor)

        with patch("app.get_connection", return_value=connection):
            response = self.client.post(
                "/trips/7",
                data={
                    "action": "add",
                    "country_id": "3",
                    "in_date": "2026-06-01",
                    "out_date": "2026-06-05",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/trips/7")
        self.assertEqual(cursor.binding("UPDATE trip_country_list SET visit_purpose"), (None, 91))
        self.assertEqual(
            next(p for q,p in cursor.executions if q.startswith("INSERT INTO trip_country_list") and "stayed_day" in q),
            (7, 3, date(2026, 6, 1), date(2026, 6, 5), 4),
        )
        self.assertTrue(connection.committed)

    def test_detail_edits_country_and_recalculates_stayed_day(self):
        cursor = FakeCursor(
            fetchone_results=[
                self.trip,
                {"trip_country_id": 11, "in_date": None, "out_date": None, "target_id": 3, "score": None, "visit_purpose": None},
                {"country_id": 4},
            ]
        )
        connection = FakeConnection(cursor)

        with patch("app.get_connection", return_value=connection):
            response = self.client.post(
                "/trips/7",
                data={
                    "action": "edit",
                    "trip_country_id": "11",
                    "country_id": "4",
                    "in_date": "2026-07-10",
                    "out_date": "2026-07-13",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/trips/7")
        self.assertEqual(cursor.binding("UPDATE trip_country_list SET visit_purpose"), (None, 11))
        self.assertEqual(
            next(p for q,p in cursor.executions if q.startswith("UPDATE trip_country_list") and "stayed_day" in q),
            (4, date(2026, 7, 10), date(2026, 7, 13), 3, 11, 7),
        )
        self.assertTrue(connection.committed)

    def test_detail_rejects_reversed_country_dates(self):
        cursor = FakeCursor(
            fetchone_results=[self.trip],
            fetchall_results=[[], []],
        )
        connection = FakeConnection(cursor)

        with patch("app.get_connection", return_value=connection):
            response = self.client.post(
                "/trips/7",
                data={
                    "action": "add",
                    "country_id": "3",
                    "in_date": "2026-06-05",
                    "out_date": "2026-06-01",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("시작일은 종료일보다 늦을 수 없습니다.", response.text)
        self.assertFalse(connection.committed)

    def test_independent_trip_country_menu_is_removed(self):
        response = self.client.get("/trip-countries")

        self.assertEqual(response.status_code, 404)

    def test_trip_locations_shows_country_locations_and_trip_location_list(self):
        trip_country = {
            "trip_id": 7,
            "trip_name": "Summer Trip",
            "trip_in_date": date(2026, 6, 1),
            "trip_out_date": date(2026, 6, 10),
            "trip_country_id": 11,
            "country_in_date": date(2026, 6, 1),
            "country_out_date": date(2026, 6, 5),
            "country_id": 3,
            "country_name": "Korea",
        }
        cursor = FakeCursor(
            fetchone_results=[trip_country],
            fetchall_results=[[],
                [{"location_id": 21, "location_name": "Seoul"}],
                [
                    {
                        "trip_location_id": 31,
                        "location_id": 21,
                        "location_name": "Seoul",
                        "location_in": date(2026, 6, 1),
                        "location_out": date(2026, 6, 3),
                        "stayed_day": 2,
                    }
                ],
            ],
        )
        connection = FakeConnection(cursor)

        with patch("app.get_connection", return_value=connection):
            response = self.client.get("/trips/7/countries/3/locations")

        location_query, location_params = cursor.executions[2]
        trip_location_query, trip_location_params = cursor.executions[3]
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Summer Trip", response.data)
        self.assertIn(b"Korea", response.data)
        self.assertIn(b"Seoul", response.data)
        self.assertIn("체류 일수", response.text)
        self.assertIn("FROM location_list", location_query)
        self.assertIn("WHERE country_id = %s", location_query)
        self.assertEqual(location_params, (3,))
        self.assertIn("FROM trip_location_list tl", trip_location_query)
        self.assertEqual(trip_location_params, (7, 3))

    def test_trip_locations_adds_location_for_trip_and_country(self):
        trip_country = {
            "trip_id": 7,
            "trip_name": "Summer Trip",
            "country_id": 3,
            "country_name": "Korea",
        }
        cursor = FakeCursor(
            fetchone_results=[
                {"trip_id": 7},
                trip_country,
                {"location_id": 21},
            ]
        )
        cursor.parents = [dict(visit_id=11,trip_id=7,country_id=3,start=date(2026,6,1),end=date(2026,6,5))]
        connection = FakeConnection(cursor)

        with patch("app.get_connection", return_value=connection):
            response = self.client.post(
                "/trips/7/countries/3/locations",
                data={
                    "action": "add",
                    "location_id": "21",
                    "location_in": "2026-06-01",
                    "location_out": "2026-06-03",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/trips/7/countries/3/locations")
        self.assertEqual(cursor.binding("UPDATE trip_location_list SET trip_country_id"), (11, None, 91))
        self.assertEqual(
            next(p for q,p in cursor.executions if q.startswith("INSERT INTO trip_location_list") and "stayed_day" in q),
            (7, 3, 21, date(2026, 6, 1), date(2026, 6, 3), 2),
        )
        self.assertTrue(connection.committed)

    def test_trip_locations_edits_location_for_trip_and_country(self):
        trip_country = {
            "trip_id": 7,
            "trip_name": "Summer Trip",
            "country_id": 3,
            "country_name": "Korea",
        }
        cursor = FakeCursor(
            fetchone_results=[
                {"trip_id": 7},
                trip_country,
                {"trip_location_id": 31, "location_id": 21, "trip_country_id": 11, "visit_purpose": None, "target_id": 21, "score": None, "memo": None},
                {"location_id": 22},
            ]
        )
        cursor.parents = [dict(visit_id=11,trip_id=7,country_id=3,start=date(2026,6,1),end=date(2026,6,5))]
        connection = FakeConnection(cursor)

        with patch("app.get_connection", return_value=connection):
            response = self.client.post(
                "/trips/7/countries/3/locations",
                data={
                    "action": "edit",
                    "trip_location_id": "31",
                    "location_id": "22",
                    "location_in": "2026-06-02",
                    "location_out": "2026-06-04",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/trips/7/countries/3/locations")
        self.assertEqual(cursor.binding("UPDATE trip_location_list SET trip_country_id"), (11, None, 31))
        self.assertEqual(
            next(p for q,p in cursor.executions if q.startswith("UPDATE trip_location_list") and "stayed_day" in q),
            (date(2026, 6, 2), 22, date(2026, 6, 2), date(2026, 6, 4), 2, 31, 7, 3),
        )
        self.assertTrue(connection.committed)

    def test_trip_locations_rejects_location_from_another_country(self):
        trip_country = {
            "trip_id": 7,
            "trip_name": "Summer Trip",
            "country_id": 3,
            "country_name": "Korea",
        }
        cursor = FakeCursor(
            fetchone_results=[
                {"trip_id": 7},
                trip_country,
                None,
            ],
            fetchall_results=[[], []],
        )
        connection = FakeConnection(cursor)

        with patch("app.get_connection", return_value=connection):
            response = self.client.post(
                "/trips/7/countries/3/locations",
                data={
                    "action": "add",
                    "location_id": "99",
                    "location_in": "2026-06-01",
                    "location_out": "2026-06-03",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("선택한 국가에 등록된 도시를 선택해 주세요.", response.text)
        self.assertFalse(connection.committed)


    def visit_request(self, kind, action, start, end, existing=()):
        country = kind == "country"
        url = "/trips/7" if country else "/trips/7/countries/3/locations"
        target = "country_id" if country else "location_id"
        first, last = ("in_date", "out_date") if country else ("location_in", "location_out")
        pk = "trip_country_id" if country else "trip_location_id"
        data = {"action": action, target: "3" if country else "21", first: start, last: end}
        records = [self.trip] if country else [
            {"trip_id": 7},
            {"trip_id": 7, "trip_name": "Summer Trip", "country_id": 3, "country_name": "Korea"},
        ]
        if action == "edit":
            data[pk] = "11"
            records.append({pk: 11, target: int(data[target]), "target_id": int(data[target]),
                            "trip_country_id": 11, "visit_purpose": None, "in_date": None, "out_date": None, "location_in": None, "location_out": None, "score": None, "memo": None})
        invalid = start == "invalid" or (start and end and start > end)
        if not invalid:
            records.append({target: int(data[target])})
        rows = [{"period_start": a, "period_end": b} for a, b in existing]
        responses = [[]] if not country and action == "edit" else []
        responses += [rows, []] if invalid and not country else [rows, [], []]
        cursor = FakeCursor(records, responses)
        if not country:
            cursor.parents = [dict(visit_id=11, trip_id=7, country_id=3, start=None, end=None)]
        connection = FakeConnection(cursor)
        with patch("app.get_connection", return_value=connection):
            response = self.client.post(url, data=data)
        return response, connection, cursor

    def test_visit_conflict_policy(self):
        d = lambda day: date(2026, 6, day)
        cases = [
            (d(17), d(21), d(17), d(21), True),
            (d(18), d(20), d(17), d(21), True),
            (d(15), d(19), d(17), d(21), True),
            (d(19), d(23), d(17), d(21), True),
            (d(15), d(23), d(17), d(21), True),
            (d(21), d(23), d(17), d(21), False),
            (d(15), d(17), d(17), d(21), False),
            (d(19), d(19), d(17), d(21), True),
            (d(17), d(17), d(17), d(21), False),
            (d(21), d(21), d(17), d(21), False),
            (d(19), d(19), d(19), d(19), True),
            (d(23), d(25), d(17), d(21), False),
            (None, d(21), d(17), d(21), False),
            (d(17), None, d(17), d(21), False),
            (None, None, None, None, False),
            (d(17), d(21), None, d(21), False),
            (date(2011, 2, 25), date(2011, 2, 26), date(2011, 2, 12), date(2011, 2, 17), False),
            (date(2013, 3, 2), date(2013, 3, 2), date(2013, 2, 22), date(2013, 2, 22), False),
        ]
        for start, end, old_start, old_end, expected in cases:
            with self.subTest(case=(start, end, old_start, old_end)):
                self.assertEqual(visit_period_conflicts(start, end, old_start, old_end), expected)
                self.assertEqual(visit_period_conflicts(old_start, old_end, start, end), expected)

    def test_visit_add_and_edit_reject_duplicate_and_overlap(self):
        for kind in ("country", "location"):
            for action in ("add", "edit"):
                for start, end in (("2026-06-17", "2026-06-21"), ("2026-06-18", "2026-06-20"), ("2026-06-19", "2026-06-19")):
                    with self.subTest(kind=kind, action=action, start=start, end=end):
                        response, connection, cursor = self.visit_request(
                            kind, action, start, end, [(date(2026, 6, 17), date(2026, 6, 21))],
                        )
                        self.assertEqual(response.status_code, 200)
                        self.assertIn("중복되거나 겹치는 방문 기간", response.text)
                        self.assertFalse(connection.committed)
                        self.assertFalse(any(q.startswith(("INSERT ", "UPDATE ")) for q, _ in cursor.executions))
                        self.assertIn("FOR UPDATE", cursor.executions[1][0])

    def test_visit_add_and_edit_allow_boundary_and_revisit(self):
        for kind in ("country", "location"):
            for action in ("add", "edit"):
                for start, end in (
                    ("2026-06-17", "2026-06-17"),  # Day visit on the arrival date.
                    ("2026-06-21", "2026-06-21"),  # Day visit on the departure date.
                    ("2026-06-21", "2026-06-23"),
                    ("2026-06-23", "2026-06-25"),
                ):
                    with self.subTest(kind=kind, action=action, start=start):
                        response, connection, cursor = self.visit_request(
                            kind, action, start, end, [(date(2026, 6, 17), date(2026, 6, 21))],
                        )
                        self.assertEqual(response.status_code, 302)
                        self.assertTrue(connection.committed)
                        query, params = next((q, p) for q, p in cursor.executions if "AS period_start" in q)
                        self.assertIn("trip_id = %s AND " + ("country_id" if kind == "country" else "location_id") + " = %s", query)
                        self.assertEqual(params, (7, 3 if kind == "country" else 21) + ((11,) if action == "edit" else ()))
                        self.assertEqual(" <> %s" in query, action == "edit")
                        self.assertNotIn("FOR UPDATE", query)

    def test_visit_unknown_dates_allowed_and_invalid_dates_rejected(self):
        for kind in ("country", "location"):
            for action in ("add", "edit"):
                for start, end in (("", ""), ("2026-06-17", ""), ("", "2026-06-21")):
                    with self.subTest(kind=kind, action=action, start=start, end=end):
                        response, connection, cursor = self.visit_request(kind, action, start, end)
                        self.assertEqual(response.status_code, 302)
                        self.assertTrue(connection.committed)
                        self.assertFalse(any("AS period_start" in q for q, _ in cursor.executions))
                        params = next(p for q,p in cursor.executions if q.startswith(("INSERT", "UPDATE")) and "stayed_day" in q)
                        stayed_index = 4 if action == "add" else 3
                        if kind == "location":
                            stayed_index += 1
                        self.assertIsNone(params[stayed_index])
                for start, end in (("invalid", ""), ("2026-06-22", "2026-06-21")):
                    with self.subTest(kind=kind, action=action, start=start, end=end):
                        response, connection, cursor = self.visit_request(kind, action, start, end)
                        self.assertEqual(response.status_code, 200)
                        self.assertFalse(connection.committed)
                        self.assertFalse(any(q.startswith(("INSERT ", "UPDATE ")) for q, _ in cursor.executions))

    def test_visit_query_is_scoped_to_same_trip_and_target(self):
        for kind in ("country", "location"):
            for action in ("add", "edit"):
                with self.subTest(kind=kind, action=action):
                    # DB returns no records for the selected target, even if other cities overlap.
                    response, connection, cursor = self.visit_request(kind, action, "2026-02-18", "2026-02-18")
                    self.assertEqual(response.status_code, 302)
                    self.assertTrue(connection.committed)
                    query, params = next((q, p) for q, p in cursor.executions if "AS period_start" in q)
                    self.assertIn("WHERE trip_id = %s AND ", query)
                    self.assertEqual(params[:2], (7, 3 if kind == "country" else 21))


class TimelineOrderTest(unittest.TestCase):
    def test_same_day_separates_visits_pending_and_warnings(self):
        day = date(2026, 1, 1)
        visits = [dict(trip_country_id=i, country_id=i, in_date=day, out_date=day)
                  for i in (1, 2)]
        visits.append(dict(trip_country_id=3, country_id=1, in_date=date(2026, 1, 2),
                           out_date=date(2026, 1, 3)))
        cities = [dict(trip_location_id=i, location_id=i, country_id=country, location_in=day,
                       location_out=None if i in (5, 6) else day, mismatch=i == 7)
                  for i, country in enumerate((1, 2, 1, 2, 1, 1, 1, 4, 4), 1)]
        for city, parent in zip(cities, (1,2,1,2,None,None,1,None,None)):
            city["trip_country_id"] = parent
        pending = group_trip_cities(visits, cities)
        _, groups = timeline_order(visits, cities, pending)
        self.assertEqual(groups, [[1, 3], [2, 4], [5, 6]])


if __name__ == "__main__":
    unittest.main()
