import unittest
from unittest.mock import patch

from app import app
from test_locations import FakeConnection, FakeCursor


class RegionValidationTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.region = {"region_id": 2, "region_name_ko": "아시아"}
        self.country = dict(country_id=1, country_name="Japan",
                            country_name_ko="일본", visit_status="TRIP",
                            visit_count=1, unlimited_visit_yn="N", region_id=2)
        self.location = dict(location_id=1, country_id=1, location_name="Tokyo",
                             location_name_ko="도쿄", visit_status="TRIP",
                             visit_count=1, unlimited_visit_yn="N", region_id=2)

    def cases(self):
        country_form = dict(country_name="Japan", country_name_ko="일본",
                            visit_status="TRIP", visit_count="1")
        location_form = dict(country_id="1", location_name="Tokyo",
                             location_name_ko="도쿄", visit_status="TRIP",
                             visit_count="1")
        for modal in (False, True):
            for path, data, records, lists, index in (
                ("/countries/add", country_form, [{"acquired": 1}, None], [[self.region]], 5),
                ("/countries/1/edit", country_form, [{"acquired": 1}, self.country, None], [[self.region]], 5),
                ("/locations/add", location_form, [{"country_id": 1}, None], [[self.country], [self.region]], 6),
                ("/locations/1/edit", location_form, [self.location, {"country_id": 1}, None], [[self.country], [self.region]], 6),
            ):
                url = path + ("?modal=" + ("add" if path.endswith("/add") else "edit") if modal else "")
                yield url, data, records, lists, index, modal

    def post(self, url, data, records, lists):
        cursor = FakeCursor(records, lists)
        cursor.lastrowid = 10
        conn = FakeConnection(cursor)
        with patch("app.get_connection", return_value=conn):
            response = self.client.post(url, data=data)
        return response, conn, cursor

    def test_invalid_region_formats_do_not_write(self):
        for url, data, records, lists, _, _ in self.cases():
            for value in ("abc", "-1", "0", "1.5", "2147483648", "²", "２", " ", "1e2", "9" * 100):
                with self.subTest(url=url, value=value):
                    response, conn, cursor = self.post(url, dict(data, region_id=value), records, lists)
                    self.assertEqual(response.status_code, 200)
                    self.assertIn("등록된 지역을 선택해 주세요.", response.get_data(as_text=True))
                    self.assertFalse(conn.committed)
                    self.assertFalse(any(q.startswith(("INSERT ", "UPDATE ")) for q, _ in cursor.executions))
                    self.assertFalse(any("FOR SHARE" in q for q, _ in cursor.executions))

    def test_unknown_region_does_not_write(self):
        for url, data, records, lists, _, _ in self.cases():
            with self.subTest(url=url):
                response, conn, cursor = self.post(url, dict(data, region_id="999"), records + [None], lists)
                self.assertEqual(response.status_code, 200)
                self.assertIn("등록된 지역을 선택해 주세요.", response.get_data(as_text=True))
                self.assertFalse(conn.committed)
                self.assertFalse(any(q.startswith(("INSERT ", "UPDATE ")) for q, _ in cursor.executions))
                self.assertIn(("SELECT region_id FROM region_list WHERE region_id = %s FOR SHARE", (999,)), cursor.executions)

    def test_existing_region_is_saved_as_integer(self):
        for url, data, records, lists, index, modal in self.cases():
            with self.subTest(url=url):
                response, conn, cursor = self.post(url, dict(data, region_id="2"), records + [self.region], lists)
                self.assertEqual(response.status_code, 303 if modal else 302)
                self.assertTrue(conn.committed)
                self.assertEqual(cursor.executions[-1][1][index], 2)

    def test_missing_or_empty_region_is_saved_as_null(self):
        for url, data, records, lists, index, modal in self.cases():
            for payload in (data, dict(data, region_id="")):
                with self.subTest(url=url, payload=payload):
                    response, conn, cursor = self.post(url, payload, records, lists)
                    self.assertEqual(response.status_code, 303 if modal else 302)
                    self.assertTrue(conn.committed)
                    self.assertIsNone(cursor.executions[-1][1][index])
                    self.assertFalse(any("FOR SHARE" in q for q, _ in cursor.executions))
