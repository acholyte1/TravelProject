import unittest
from unittest.mock import patch

from app import app


class FakeCursor:
    def __init__(self, fetchone_results=None, fetchall_results=None):
        self.fetchone_results = list(fetchone_results or [])
        self.fetchall_results = list(fetchall_results or [])
        self.executions = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, query, params=None):
        self.executions.append((" ".join(query.split()), params))

    def fetchone(self):
        return self.fetchone_results.pop(0)

    def fetchall(self):
        return self.fetchall_results.pop(0)


class FakeConnection:
    def __init__(self, cursor):
        self.test_cursor = cursor
        self.committed = False
        self.closed = False

    def cursor(self, *args, **kwargs):
        return self.test_cursor

    def commit(self):
        self.committed = True

    def close(self):
        self.closed = True


class LocationRoutesTest(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_location_list_searches_both_names_and_displays_fallback_name(self):
        cursor = FakeCursor(
            fetchall_results=[
                [],
                [],
                [{"location_id": 1, "location_name": "서울"}],
            ]
        )
        connection = FakeConnection(cursor)

        with patch("app.get_connection", return_value=connection):
            response = self.client.get("/locations?location_name=Seoul")

        query, params = cursor.executions[2]
        self.assertEqual(response.status_code, 200)
        self.assertIn("c.location_name LIKE %s OR c.location_name_ko LIKE %s", query)
        self.assertIn(
            "COALESCE(NULLIF(c.location_name_ko, ''), c.location_name) AS location_name",
            query,
        )
        self.assertEqual(params, ["%Seoul%", "%Seoul%"])
        self.assertIn("서울".encode(), response.data)
        html = response.get_data(as_text=True)
        self.assertIn('data-record-view="/locations/1/edit?modal=detail">서울</button>', html)
        self.assertIn('data-record-view="/locations/add?modal=add">도시 추가</a>', html)
        self.assertIn('data-detail-title="도시 상세"', html)
        self.assertNotIn("<th>작업</th>", html)

    def test_add_location_saves_optional_korean_name(self):
        cursor = FakeCursor(fetchone_results=[{"country_id": 1}])
        connection = FakeConnection(cursor)

        with patch("app.get_connection", return_value=connection):
            response = self.client.post(
                "/locations/add",
                data={
                    "country_id": "1",
                    "location_name": "Seoul",
                    "location_name_ko": "서울",
                    "visit_status": "TRIP",
                    "visit_count": "2",
                    "region_id": "1",
                },
            )

        query, params = cursor.executions[1]
        self.assertEqual(response.status_code, 302)
        self.assertIn("location_name_ko", query)
        self.assertEqual(params, (1, "Seoul", "서울", "TRIP", 2, "1"))
        self.assertTrue(connection.committed)

    def test_edit_location_loads_and_updates_korean_name(self):
        location = {
            "location_id": 1,
            "country_id": 1,
            "location_name": "Seoul",
            "location_name_ko": "서울",
            "visit_status": "TRIP",
            "visit_count": 2,
            "region_id": 1,
        }
        cursor = FakeCursor(fetchone_results=[location, {"country_id": 1}])
        connection = FakeConnection(cursor)

        with patch("app.get_connection", return_value=connection):
            response = self.client.post(
                "/locations/1/edit",
                data={
                    "country_id": "1",
                    "location_name": "Busan",
                    "location_name_ko": "부산",
                    "visit_status": "STAY",
                    "visit_count": "3",
                    "region_id": "1",
                },
            )

        select_query, _ = cursor.executions[0]
        update_query, params = cursor.executions[2]
        self.assertEqual(response.status_code, 302)
        self.assertIn("location_name_ko", select_query)
        self.assertIn("location_name_ko = %s", update_query)
        self.assertEqual(params, (1, "Busan", "부산", "STAY", 3, "1", 1))
        self.assertTrue(connection.committed)


class LocationModalTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.location = {
            "location_id": 1,
            "country_id": 1,
            "location_name": "Seoul",
            "location_name_ko": "서울",
            "visit_status": "TRIP",
            "visit_count": 2,
            "region_id": 2,
        }
        self.form = dict(
            country_id="1", location_name="Busan", location_name_ko="부산",
            visit_status="STAY", visit_count="3", region_id="2",
        )
        self.detail_url = "/locations/1/edit?modal=detail"
        self.edit_url = "/locations/1/edit?modal=edit"
        self.add_url = "/locations/add?modal=add"

    def connection(self, records=()):
        return FakeConnection(FakeCursor(records, [
            [{"country_id": 1, "country_name": "대한민국"}],
            [{"region_id": 2, "region_name_ko": "아시아"}],
        ]))

    def test_detail_and_edit_fragments_link_to_each_other(self):
        with patch("app.get_connection", side_effect=[
            self.connection([self.location]), self.connection([self.location]),
        ]):
            detail = self.client.get(self.detail_url).get_data(as_text=True)
            edit = self.client.get(self.edit_url).get_data(as_text=True)

        for value in ("대한민국", "Seoul", "서울", "여행", "아시아"):
            self.assertIn(f"<dd>{value}</dd>", detail)
        self.assertIn(f'data-record-view="{self.edit_url}">수정</button>', detail)
        self.assertIn(f'action="{self.edit_url}" data-record-title="도시 수정"', edit)
        self.assertIn('<button type="submit" class="admin-button admin-button--primary">저장</button>', edit)
        self.assertIn(f'data-record-view="{self.detail_url}">취소</button>', edit)
        self.assertNotIn("<html", edit)

    def test_modal_edit_returns_updated_detail(self):
        save = self.connection([self.location, {"country_id": 1}])
        updated = dict(self.location, location_name="Busan", location_name_ko="부산", visit_count=3)
        with patch("app.get_connection", side_effect=[save, self.connection([updated])]):
            response = self.client.post(self.edit_url, data=self.form, follow_redirects=True)

        self.assertTrue(save.committed)
        self.assertEqual(response.history[0].status_code, 303)
        self.assertEqual(response.history[0].location, self.detail_url)
        self.assertIn("<dd>부산</dd>", response.get_data(as_text=True))

    def test_modal_add_returns_created_detail(self):
        save = self.connection([{"country_id": 1}])
        save.test_cursor.lastrowid = 25
        created = dict(self.location, location_id=25, location_name="Busan", location_name_ko="부산")
        with patch("app.get_connection", side_effect=[
            self.connection(), save, self.connection([created]),
        ]):
            form = self.client.get(self.add_url).get_data(as_text=True)
            response = self.client.post(self.add_url, data=self.form, follow_redirects=True)

        self.assertIn(f'action="{self.add_url}" data-record-title="도시 추가"', form)
        self.assertNotIn("<html", form)
        self.assertTrue(save.committed)
        self.assertEqual(response.history[0].status_code, 303)
        self.assertEqual(response.history[0].location, "/locations/25/edit?modal=detail")
        self.assertIn("<dd>25</dd>", response.get_data(as_text=True))

    def test_modal_add_and_edit_keep_values_when_country_does_not_exist(self):
        for url, records in ((self.add_url, [None]), (self.edit_url, [self.location, None])):
            with self.subTest(url=url):
                connection = self.connection(records)
                with patch("app.get_connection", return_value=connection):
                    response = self.client.post(url, data=dict(self.form, country_id="99"))

                html = response.get_data(as_text=True)
                self.assertEqual(response.status_code, 200)
                self.assertIn("등록된 국가를 선택해 주세요.", html)
                self.assertIn('name="location_name" value="Busan"', html)
                self.assertIn(f'action="{url}"', html)
                self.assertFalse(connection.committed)


if __name__ == "__main__":
    unittest.main()
