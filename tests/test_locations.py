import unittest
from unittest.mock import patch

import pymysql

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
        cursor = FakeCursor(fetchone_results=[{"country_id": 1}, None, {"region_id": 1}])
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

        query, params = cursor.executions[3]
        self.assertEqual(response.status_code, 302)
        self.assertIn("location_name_ko", query)
        self.assertEqual(params, (1, "Seoul", "서울", "TRIP", 2, "N", 1))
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
        cursor = FakeCursor(fetchone_results=[location, {"country_id": 1}, None, {"region_id": 1}])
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
        update_query, params = cursor.executions[4]
        self.assertEqual(response.status_code, 302)
        self.assertIn("location_name_ko", select_query)
        self.assertIn("location_name_ko = %s", update_query)
        self.assertEqual(params, (1, "Busan", "부산", "STAY", 3, "N", 1, 1))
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

    def connection(self, records=(), *, trips=()):
        return FakeConnection(FakeCursor(records, [
            [{"country_id": 1, "country_name": "대한민국"}],
            [{"region_id": 2, "region_name_ko": "아시아"}],
            list(trips),
        ]))

    def test_detail_and_edit_fragments_link_to_each_other(self):
        with patch("app.get_connection", side_effect=[
            self.connection([self.location]), self.connection([self.location]),
        ]):
            detail = self.client.get(self.detail_url).get_data(as_text=True)
            edit = self.client.get(self.edit_url).get_data(as_text=True)

        for value in ("Seoul", "서울", "여행", "아시아"):
            self.assertIn(f"<dd>{value}</dd>", detail)
        self.assertIn('<dd><a href="/countries/1/edit?modal=detail&amp;return_location=1"', detail)
        self.assertIn('return_location=1">대한민국</a></dd>', detail)
        self.assertIn("연결된 여행이 없습니다.", detail)
        self.assertIn(f'data-record-view="{self.edit_url}">수정</button>', detail)
        self.assertNotIn("뒤로 가기", detail)
        self.assertNotIn("data-record-keep-list", detail)
        self.assertIn(f'action="{self.edit_url}" data-record-title="도시 수정"', edit)
        self.assertIn('data-name-check="/locations/1/edit/check-name"', edit)
        self.assertIn('<button type="submit" class="admin-button admin-button--primary">저장</button>', edit)
        self.assertIn(f'data-record-view="{self.detail_url}">취소</button>', edit)
        for html in (detail, edit):
            self.assertLess(html.index("도시명 (한글)"), html.index("도시명 (영문)"))
        self.assertNotIn("<html", edit)

    def test_city_detail_lists_trips_linked_to_that_city(self):
        trip = {"trip_id": 7, "trip_name": "봄 여행", "in_date": "2026-04-01", "out_date": "2026-04-05"}
        connection = self.connection([self.location], trips=[
            dict(trip, score=8, start_date="2026-04-01", end_date="2026-04-02"),
            dict(trip, score=8, start_date="2026-04-04", end_date=None),
        ])
        with patch("app.get_connection", return_value=connection):
            response = self.client.get(self.detail_url + "&from_country=2")

        html = response.get_data(as_text=True)
        self.assertIn('/trips/7?modal=detail&amp;from_location=1&amp;location_origin_country=2">봄 여행</button>', html)
        self.assertLess(html.index("</dl>"), html.index("연결된 여행"))
        self.assertNotIn("연결된 여행이 없습니다.", html)
        self.assertIn('<th scope="col">도시 체류 기간 · 평점</th>', html)
        self.assertEqual(html.count(">봄 여행</button>"), 1)
        self.assertIn("<div>2026-04-01 ~ 2026-04-02 · 8</div>", html)
        self.assertIn("<div>2026-04-04 ~ — · 8</div>", html)
        query, params = connection.test_cursor.executions[-1]
        self.assertIn("tl.location_in AS start_date, tl.location_out AS end_date", query)
        self.assertIn("JOIN trip_location_list tl ON tl.trip_id = t.trip_id", query)
        self.assertIn("WHERE t.is_deleted = 0 AND tl.location_id = %s", query)
        self.assertEqual(params, (1,))

    def test_unlimited_location_edit_and_release(self):
        location = dict(self.location, visit_count=None, unlimited_visit_yn="Y")
        with patch("app.get_connection", return_value=self.connection([location])):
            html = self.client.get(self.edit_url).get_data(as_text=True)
        self.assertIn('name="unlimited_visit_yn" value="Y" checked', html)
        self.assertIn('step="1" disabled', html)
        for flag, count in (("Y", None), ("N", 3)):
            with self.subTest(flag=flag):
                save = self.connection([location, {"country_id": 1}, None, {"region_id": 2}])
                data = dict(self.form, unlimited_visit_yn=flag)
                if count is None:
                    del data["visit_count"]
                with patch("app.get_connection", return_value=save):
                    response = self.client.post(self.edit_url, data=data)
                self.assertEqual(response.status_code, 303)
                self.assertTrue(save.committed)
                self.assertEqual(save.test_cursor.executions[-1][1],
                                 (1, "Busan", "부산", "STAY", count, flag, 2, 1))

    def test_modal_edit_returns_updated_detail(self):
        save = self.connection([self.location, {"country_id": 1}, None, {"region_id": 2}])
        updated = dict(self.location, location_name="Busan", location_name_ko="부산", visit_count=3)
        with patch("app.get_connection", side_effect=[save, self.connection([updated])]):
            response = self.client.post(self.edit_url, data=self.form, follow_redirects=True)

        self.assertTrue(save.committed)
        self.assertEqual(response.history[0].status_code, 303)
        self.assertEqual(response.history[0].location, self.detail_url)
        self.assertIn("<dd>부산</dd>", response.get_data(as_text=True))

    def test_city_opened_from_country_keeps_return_path_through_edit_and_save(self):
        detail_url = f"{self.detail_url}&from_country=1&city_name=Busan&city_page=2"
        edit_url = f"{self.edit_url}&from_country=1&city_name=Busan&city_page=2"
        return_url = "/countries/1/edit?modal=detail&amp;city_name=Busan&amp;city_page=2"
        save = self.connection([self.location, {"country_id": 2}, None, {"region_id": 2}])
        updated = dict(self.location, country_id=2, location_name_ko="부산", visit_count=3)
        with patch("app.get_connection", side_effect=[
            self.connection([self.location]), self.connection([self.location]),
            save, self.connection([updated]),
        ]):
            detail = self.client.get(detail_url).get_data(as_text=True)
            edit = self.client.get(edit_url).get_data(as_text=True)
            response = self.client.post(
                edit_url, data=dict(self.form, country_id="2"), follow_redirects=True,
            )

        self.assertIn('data-record-title="도시 상세" data-record-keep-list', detail)
        self.assertIn(f'data-record-view="{edit_url.replace("&", "&amp;")}">수정</button>', detail)
        self.assertIn(f'data-record-view="{return_url}">뒤로 가기</button>', detail)
        self.assertIn(f'action="{edit_url.replace("&", "&amp;")}"', edit)
        self.assertIn(f'data-record-view="{detail_url.replace("&", "&amp;")}">취소</button>', edit)
        self.assertEqual(response.history[0].status_code, 303)
        self.assertEqual(response.history[0].location, detail_url)
        self.assertTrue(save.committed)
        updated_html = response.get_data(as_text=True)
        self.assertIn("<dd>부산</dd>", updated_html)
        self.assertIn(f'data-record-view="{return_url}">뒤로 가기</button>', updated_html)

    def test_modal_add_returns_created_detail(self):
        save = self.connection([{"country_id": 1}, None, {"region_id": 2}])
        save.test_cursor.lastrowid = 25
        created = dict(self.location, location_id=25, location_name="Busan", location_name_ko="부산")
        with patch("app.get_connection", side_effect=[
            self.connection(), save, self.connection([created]),
        ]):
            form = self.client.get(self.add_url).get_data(as_text=True)
            response = self.client.post(self.add_url, data=self.form, follow_redirects=True)

        self.assertIn(f'action="{self.add_url}" data-record-title="도시 추가"', form)
        self.assertIn('data-name-check="/locations/add/check-name"', form)
        self.assertLess(form.index("도시명 (한글)"), form.index("도시명 (영문)"))
        self.assertNotIn("<html", form)
        self.assertTrue(save.committed)
        self.assertEqual(response.history[0].status_code, 303)
        self.assertEqual(response.history[0].location, "/locations/25/edit?modal=detail")
        self.assertIn("<dd>25</dd>", response.get_data(as_text=True))

    def test_add_rejects_name_conflict_within_selected_country(self):
        connection = self.connection([{"country_id": 1}, {"location_id": 9}])
        with patch("app.get_connection", return_value=connection):
            response = self.client.post(self.add_url, data=self.form)

        query, params = connection.test_cursor.executions[1]
        self.assertIn("WHERE country_id = %s AND (location_name = %s OR location_name_ko = %s)", query)
        self.assertEqual(params, (1, "Busan", "부산"))
        html = response.get_data(as_text=True)
        self.assertIn("선택한 국가에 이미 등록된 도시입니다.", html)
        self.assertIn('name="location_name" value="Busan"', html)
        self.assertFalse(any("INSERT" in sql for sql, _ in connection.test_cursor.executions))
        self.assertFalse(connection.committed)

    def test_add_without_korean_name_checks_english_name_only(self):
        connection = self.connection([{"country_id": 1}, None, {"region_id": 2}])
        with patch("app.get_connection", return_value=connection):
            response = self.client.post("/locations/add", data=dict(self.form, location_name_ko=" "))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(connection.test_cursor.executions[1][1], (1, "Busan", None))
        self.assertEqual(connection.test_cursor.executions[3][1][:3], (1, "Busan", None))

    def test_check_name_uses_selected_country(self):
        for country_id, record in ((1, {"location_id": 9}), (2, None)):
            with self.subTest(country_id=country_id):
                connection = self.connection([record])
                with patch("app.get_connection", return_value=connection):
                    response = self.client.get("/locations/add/check-name", query_string={
                        "country_id": country_id, "name": " Busan ", "name_ko": " 부산 ",
                    })

                self.assertEqual(response.json, {"duplicate": record is not None})
                query, params = connection.test_cursor.executions[0]
                self.assertIn("WHERE country_id = %s AND (location_name = %s OR location_name_ko = %s)", query)
                self.assertEqual(params, (country_id, "Busan", "부산"))
                self.assertEqual(len(connection.test_cursor.executions), 1)

    def test_check_name_requires_a_country(self):
        with patch("app.get_connection") as connect:
            response = self.client.get("/locations/add/check-name?name=Busan")

        self.assertEqual(response.json, {"duplicate": False})
        connect.assert_not_called()

    def test_edit_checks_name_in_destination_country_and_excludes_current_city(self):
        existing = {"location_id": 9}
        check = self.connection([existing])
        save = self.connection([self.location, {"country_id": 2}, existing])
        with patch("app.get_connection", side_effect=[check, save]):
            preview = self.client.get("/locations/1/edit/check-name", query_string={
                "country_id": 2, "name_ko": "부산",
            })
            result = self.client.post(self.edit_url, data=dict(self.form, country_id="2"))

        self.assertEqual(preview.json, {"duplicate": True})
        self.assertIn("선택한 국가에 이미 등록된 도시입니다.", result.get_data(as_text=True))
        for query, params in (check.test_cursor.executions[0], save.test_cursor.executions[2]):
            self.assertIn("AND location_id <> %s", query)
            self.assertEqual(params[0], 2)
            self.assertEqual(params[-2:], ("부산", 1))
        self.assertFalse(save.committed)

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

    def test_database_duplicate_rolls_back_add_and_edit(self):
        for modal in (False, True):
            for adding in (True, False):
                url = "/locations/add" if adding else "/locations/1/edit"
                if modal:
                    url += "?modal=" + ("add" if adding else "edit")
                records = [{"country_id": 1}, None, {"region_id": 2}]
                if not adding:
                    records.insert(0, self.location)
                with self.subTest(url=url):
                    connection = self.connection(records)
                    cursor = connection.test_cursor
                    original_execute = cursor.execute

                    def execute(query, params=None):
                        if query.lstrip().startswith(("INSERT ", "UPDATE ")):
                            raise pymysql.err.IntegrityError(1062, "duplicate")
                        original_execute(query, params)

                    with (
                        patch("app.get_connection", return_value=connection),
                        patch.object(cursor, "execute", side_effect=execute),
                        patch.object(connection, "rollback", create=True) as rollback,
                    ):
                        response = self.client.post(url, data=self.form)

                    self.assertEqual(response.status_code, 200)
                    html = response.get_data(as_text=True)
                    self.assertIn("선택한 국가에 이미 등록된 도시입니다.", html)
                    self.assertIn('name="location_name" value="Busan"', html)
                    rollback.assert_called_once_with()
                    self.assertFalse(connection.committed)
                    self.assertTrue(connection.closed)

    def test_unrelated_integrity_error_is_not_reported_as_duplicate(self):
        connection = self.connection([{"country_id": 1}, None, {"region_id": 2}])
        cursor = connection.test_cursor
        with (
            patch("app.get_connection", return_value=connection),
            patch.object(cursor, "execute", side_effect=[
                None, None, None, pymysql.err.IntegrityError(1452, "foreign key"),
            ]),
            patch.object(connection, "rollback", create=True) as rollback,
            patch.dict(app.config, {"TESTING": True, "PROPAGATE_EXCEPTIONS": True}),
        ):
            with self.assertRaises(pymysql.err.IntegrityError):
                self.client.post(self.add_url, data=self.form)
        rollback.assert_called_once_with()
        self.assertFalse(connection.committed)
        self.assertTrue(connection.closed)


if __name__ == "__main__":
    unittest.main()
