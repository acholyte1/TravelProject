from decimal import Decimal
import unittest
from unittest.mock import patch

import pymysql

from app import app


class FakeCursor:
    def __init__(self, fetchall_result=None):
        self.fetchall_result = fetchall_result or []
        self.executions = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, query, params=None):
        self.executions.append((" ".join(query.split()), params))

    def fetchall(self):
        return self.fetchall_result


class FakeConnection:
    def __init__(self, cursor):
        self.test_cursor = cursor
        self.closed = False

    def cursor(self, *args, **kwargs):
        return self.test_cursor

    def close(self):
        self.closed = True


class TravelSearchRoutesTest(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_reject_invalid_detail_filters(self):
        for query in ("trip_id=1,x", "country_id=-1", "location_id=0"):
            with self.subTest(query=query), patch("app.get_connection") as connect:
                self.assertEqual(self.client.get("/api/travel/search?" + query).status_code, 400)
                connect.assert_not_called()

    def test_travel_page_loads(self):
        response = self.client.get("/travel")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"/api/travel/search", response.data)
        self.assertIn(b'name="min_score"', response.data)
        self.assertIn(b'name="max_score"', response.data)
        for column in ("kind", "name", "region", "status", "avg_score"):
            self.assertIn(f'data-sort-column="{column}"'.encode(), response.data)
            for direction in ("asc", "desc"):
                self.assertIn(f'value="{column}:{direction}"'.encode(), response.data)

    def test_travel_search_returns_unified_items(self):
        cursor = FakeCursor(
            fetchall_result=[
                {
                    "id": 1,
                    "kind": "country",
                    "name": "Germany",
                    "country_name": "Germany",
                    "region_name": "Europe",
                    "visit_status": "TRIP",
                    "visit_count": 3,
                }
            ]
        )
        connection = FakeConnection(cursor)

        with patch("app.get_connection", return_value=connection):
            response = self.client.get(
                "/api/travel/search?q=Ger&kind=country&status=TRIP"
                "&sort=visit_count&direction=desc"
            )

        query, params = cursor.executions[0]
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["total"], 1)
        self.assertIn("UNION ALL", query)
        self.assertIn("location_name_en LIKE %s", query)
        self.assertIn("COALESCE(NULLIF(l.location_name_ko, ''), l.location_name)", query)
        self.assertIn("country_name_en LIKE %s", query)
        self.assertIn("COALESCE(NULLIF(c.country_name_ko, ''), c.country_name)", query)
        self.assertIn("kind = %s", query)
        self.assertIn("visit_status = %s", query)
        self.assertIn("ORDER BY visit_count DESC", query)
        self.assertEqual(
            params, ["%Ger%", "%Ger%", "%Ger%", "%Ger%", "country", "TRIP"]
        )
        self.assertTrue(connection.closed)

    def test_score_filters_bind_inclusive_bounds_and_combine(self):
        for search, clauses, bounds in (
            ("min_score=6", ["avg_score >= %s"], [Decimal("6")]),
            ("max_score=8", ["avg_score <= %s"], [Decimal("8")]),
            ("min_score=6&max_score=8", ["avg_score >= %s", "avg_score <= %s"], [Decimal("6"), Decimal("8")]),
            ("min_score=7&max_score=7", ["avg_score >= %s", "avg_score <= %s"], [Decimal("7"), Decimal("7")]),
            ("min_score=6.5&max_score=8.5", ["avg_score >= %s", "avg_score <= %s"], [Decimal("6.5"), Decimal("8.5")]),
            ("min_score=&max_score=", [], []),
        ):
            with self.subTest(search=search):
                cursor = FakeCursor()
                with patch("app.get_connection", return_value=FakeConnection(cursor)):
                    response = self.client.get("/api/travel/search?kind=location&status=TRIP&" + search)
                self.assertEqual(response.status_code, 200)
                query, params = cursor.executions[0]
                self.assertIn("LEFT JOIN country_score_view", query)
                self.assertIn("LEFT JOIN location_score_view", query)
                self.assertIn("kind = %s AND visit_status = %s", query)
                for clause in ("avg_score >= %s", "avg_score <= %s"):
                    self.assertEqual(clause in query, clause in clauses)
                self.assertEqual(params, ["location", "TRIP", *bounds])

    def test_travel_sort_whitelist_and_directions(self):
        for sort, column in (
            ("name", "name"), ("kind", "kind"), ("region", "region_name"),
            ("status", "visit_status"), ("visit_count", "visit_count"),
            ("avg_score", "avg_score"),
        ):
            for direction in ("asc", "desc"):
                with self.subTest(sort=sort, direction=direction):
                    cursor = FakeCursor()
                    with patch("app.get_connection", return_value=FakeConnection(cursor)):
                        response = self.client.get(
                            f"/api/travel/search?sort={sort}&direction={direction}&min_score=6"
                        )
                    self.assertEqual(response.status_code, 200)
                    query, params = cursor.executions[0]
                    prefix = "avg_score IS NULL ASC, " if sort == "avg_score" else ""
                    self.assertIn(f"ORDER BY {prefix}{column} {direction.upper()}, kind ASC, id DESC", query)
                    self.assertIn("WHERE avg_score >= %s", query)
                    self.assertEqual(params, [Decimal("6")])

        cursor = FakeCursor()
        with patch("app.get_connection", return_value=FakeConnection(cursor)):
            response = self.client.get("/api/travel/search?sort=invalid&direction=invalid")
        self.assertEqual(response.status_code, 200)
        self.assertIn("ORDER BY name ASC, kind ASC, id DESC", cursor.executions[0][0])

    def test_invalid_score_bounds_return_json_400_without_db(self):
        for search in ("min_score=0", "max_score=11", "min_score=foo",
                       "max_score=NaN", "min_score=Infinity",
                       "min_score=9&max_score=8", "max_score=8%20OR%201=1"):
            with self.subTest(search=search), patch("app.get_connection") as connect:
                response = self.client.get("/api/travel/search?" + search)
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.json)
                connect.assert_not_called()

    def test_average_display_matches_existing_half_up_policy(self):
        cursor = FakeCursor([{"id": 1, "avg_score": Decimal("8.25"), "score_count": 4},
                             {"id": 2, "avg_score": None, "score_count": 0}])
        with patch("app.get_connection", return_value=FakeConnection(cursor)):
            response = self.client.get("/api/travel/search")
        self.assertEqual(response.status_code, 200)
        rated, unrated = response.json["items"]
        self.assertEqual((rated["avg_score"], rated["avg_score_display"], rated["score_count"]),
                         ("8.25", "8.3", 4))
        self.assertIsNone(unrated["avg_score"])
        self.assertEqual(unrated["avg_score_display"], "-")

    def test_search_connection_failure_returns_json_503(self):
        with patch("app.get_connection", side_effect=pymysql.err.OperationalError(2003, "test DB details")):
            response = self.client.get("/api/travel/search")
        self.assertEqual(response.status_code, 503)
        self.assertTrue(response.is_json)
        self.assertEqual(set(response.get_json()), {"error"})
        self.assertNotIn("test DB details", response.get_data(as_text=True))

    def test_search_query_or_fetch_failure_closes_connection(self):
        for operation in ("execute", "fetchall"):
            with self.subTest(operation=operation):
                cursor = FakeCursor()
                connection = FakeConnection(cursor)
                with (
                    patch("app.get_connection", return_value=connection),
                    patch.object(cursor, operation, side_effect=pymysql.err.OperationalError(2013, "test DB details")),
                ):
                    response = self.client.get("/api/travel/search")
                self.assertEqual(response.status_code, 503)
                self.assertEqual(set(response.get_json()), {"error"})
                self.assertNotIn("test DB details", response.get_data(as_text=True))
                self.assertTrue(connection.closed)

    def test_search_empty_results_are_success(self):
        connection = FakeConnection(FakeCursor())
        with patch("app.get_connection", return_value=connection):
            response = self.client.get("/api/travel/search")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"items": [], "total": 0})
        self.assertTrue(connection.closed)


if __name__ == "__main__":
    unittest.main()
