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

    def test_travel_page_loads(self):
        response = self.client.get("/travel")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"/api/travel/search", response.data)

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
