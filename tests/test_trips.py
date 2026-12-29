import unittest
from datetime import date
from unittest.mock import patch

from app import app


class FakeCursor:
    def __init__(self, fetchone_result=None, fetchall_result=None):
        self.fetchone_result = fetchone_result
        self.fetchall_result = fetchall_result or []
        self.executions = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, query, params=None):
        self.executions.append((" ".join(query.split()), params))

    def fetchone(self):
        return self.fetchone_result

    def fetchall(self):
        return self.fetchall_result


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


class TripRoutesTest(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_visibility_validation(self):
        for path in ("/trips/add", "/trips/7/edit"):
            for value in ("", "y", "n", "X", " Y", ["Y", "N"]):
                with self.subTest(path=path, value=value):
                    conn = FakeConnection(FakeCursor({"trip_id": 7}))
                    with patch("app.get_connection", return_value=conn):
                        response = self.client.post(path, data={
                            "trip_name": "Test", "calendar_visible_yn": value,
                            "in_date": "2026-01-01", "out_date": "2026-01-02",
                        })
                    self.assertIn("만년달력 표시 값", response.text)
                    self.assertFalse(conn.committed)

    def test_visibility_checkbox(self):
        checked = r'name="calendar_visible_yn" value="Y"\s+checked'
        self.assertRegex(self.client.get("/trips/add").text, checked)
        for flag in ("Y", "N"):
            conn = FakeConnection(FakeCursor({"trip_id": 7, "calendar_visible_yn": flag}))
            with patch("app.get_connection", return_value=conn):
                html = self.client.get("/trips/7/edit?modal=edit").text
            (self.assertRegex if flag == "Y" else self.assertNotRegex)(html, checked)

    def test_add_trip_calculates_stayed_day(self):
        cursor = FakeCursor()
        connection = FakeConnection(cursor)

        with patch("app.get_connection", return_value=connection):
            response = self.client.post(
                "/trips/add",
                data={
                    "trip_name": "Summer Trip",
                    "trip_memo": "First memo",
                    "calendar_visible_yn": "Y",
                    "in_date": "2026-06-01",
                    "out_date": "2026-06-05",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/trips")
        self.assertEqual(
            cursor.executions[0][1],
            (
                "Summer Trip",
                "First memo",
                date(2026, 6, 1),
                date(2026, 6, 5),
                4,
                "Y", "TRIP",
            ),
        )
        self.assertTrue(connection.committed)

    def test_add_trip_rejects_reversed_dates(self):
        with patch("app.get_connection") as get_connection:
            response = self.client.post(
                "/trips/add",
                data={
                    "trip_name": "Summer Trip",
                    "in_date": "2026-06-05",
                    "out_date": "2026-06-01",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("시작일은 종료일보다 늦을 수 없습니다.", response.text)
        get_connection.assert_not_called()

    def test_trip_list_filters_deleted_rows_and_overlapping_period(self):
        cursor = FakeCursor(fetchall_result=[])
        connection = FakeConnection(cursor)

        with patch("app.get_connection", return_value=connection):
            response = self.client.get(
                "/trips?period_start=2026-06-01&period_end=2026-06-30"
                "&sort=stayed_day&direction=asc"
            )

        query, params = cursor.executions[0]
        self.assertEqual(response.status_code, 200)
        self.assertIn("WHERE is_deleted = 0", query)
        self.assertIn("out_date >= %s", query)
        self.assertIn("in_date <= %s", query)
        self.assertIn("ORDER BY stayed_day ASC", query)
        self.assertEqual(params, [date(2026, 6, 1), date(2026, 6, 30)])

    def test_edit_trip_recalculates_stayed_day(self):
        cursor = FakeCursor(
            fetchone_result={
                "trip_id": 7,
                "trip_name": "Old Name",
                "trip_memo": None,
                "in_date": date(2026, 6, 1),
                "out_date": date(2026, 6, 5),
                "stayed_day": 4,
            }
        )
        connection = FakeConnection(cursor)

        with patch("app.get_connection", return_value=connection):
            response = self.client.post(
                "/trips/7/edit",
                data={
                    "trip_name": "New Name",
                    "trip_memo": "Updated memo",
                    "in_date": "2026-07-10",
                    "out_date": "2026-07-13",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            next(p for q,p in cursor.executions if q.startswith("UPDATE trip_list SET trip_name")),
            (
                "New Name",
                "Updated memo",
                date(2026, 7, 10),
                date(2026, 7, 13),
                3,
                "N", "TRIP",
                7,
            ),
        )
        self.assertTrue(connection.committed)

    def test_delete_trip_is_soft_delete(self):
        cursor = FakeCursor()
        connection = FakeConnection(cursor)

        with patch("app.get_connection", return_value=connection):
            response = self.client.post("/trips/9/delete")

        query, params = next(row for row in cursor.executions if row[0].startswith("UPDATE trip_list"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("SET is_deleted = 1", query)
        self.assertEqual(params, (9,))
        self.assertTrue(connection.committed)


class TripModalTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.trip = {
            "trip_id": 7,
            "trip_name": "Summer Trip",
            "trip_memo": "First memo",
            "in_date": date(2026, 6, 1),
            "out_date": date(2026, 6, 5),
            "stayed_day": 4,
        }
        self.form = dict(
            trip_name="New Name", trip_memo="Updated memo",
            in_date="2026-07-10", out_date="2026-07-13",
        )
        self.detail_url = "/trips/7?modal=detail"
        self.edit_url = "/trips/7/edit?modal=edit"
        self.add_url = "/trips/add?modal=add"

    def test_list_opens_detail_without_action_column(self):
        cursor = FakeCursor(fetchall_result=[self.trip])
        with patch("app.get_connection", return_value=FakeConnection(cursor)):
            response = self.client.get("/trips?trip_name=Summer&sort=name&direction=asc")

        html = response.text
        self.assertIn(f'data-record-view="{self.detail_url}">Summer Trip</button>', html)
        self.assertIn(f'data-record-view="{self.add_url}">여행 추가</a>', html)
        self.assertNotIn('action="/trips/7/delete', html)
        self.assertNotIn("<th>작업</th>", html)
        self.assertNotIn('href="/trips/7/edit"', html)
        query, params = cursor.executions[0]
        self.assertIn("ORDER BY trip_name ASC", query)
        self.assertEqual(params, ["%Summer%"])

    def test_detail_links_to_edit_and_existing_itinerary_page(self):
        detail_cursor = FakeCursor(fetchone_result=self.trip)
        with patch("app.get_connection", side_effect=[
            FakeConnection(detail_cursor), FakeConnection(FakeCursor(fetchone_result=self.trip)),
        ]):
            detail = self.client.get(self.detail_url).text
            edit = self.client.get(self.edit_url).text

        self.assertIn("<dd>First memo</dd>", detail)
        self.assertIn(f'data-record-view="{self.edit_url}">수정</button>', detail)
        self.assertIn('href="/trips/7">여행 상세</a>', detail)
        self.assertIn('action="/trips/7/delete?modal=delete"', detail)
        self.assertIn('data-record-confirm="이 여행 기록을 삭제하시겠습니까?"', detail)
        self.assertNotIn("뒤로 가기", detail)
        self.assertEqual(len(detail_cursor.executions), 1)
        self.assertIn(f'action="{self.edit_url}" data-record-title="여행 수정"', edit)
        self.assertIn('<button type="submit" class="admin-button admin-button--primary">저장</button>', edit)
        self.assertIn(f'data-record-view="{self.detail_url}">취소</button>', edit)
        self.assertNotIn("<html", edit)

    def test_trip_opened_from_country_returns_to_trips_tab_through_edit(self):
        context = "from_country=1&city_name=Tokyo&city_page=2"
        detail_url = f"{self.detail_url}&{context}"
        edit_url = f"{self.edit_url}&{context}"
        back_path = "/countries/1/edit?modal=detail&amp;country_tab=trips&amp;city_name=Tokyo&amp;city_page=2"
        save = FakeConnection(FakeCursor(fetchone_result=self.trip))
        updated = dict(self.trip, trip_name="New Name")
        with patch("app.get_connection", side_effect=[
            FakeConnection(FakeCursor(fetchone_result=self.trip)),
            FakeConnection(FakeCursor(fetchone_result=self.trip)),
            save, FakeConnection(FakeCursor(fetchone_result=updated)),
        ]):
            detail = self.client.get(detail_url).text
            edit = self.client.get(edit_url).text
            result = self.client.post(edit_url, data=self.form, follow_redirects=True)

        self.assertIn('data-record-title="여행 상세" data-record-keep-list', detail)
        self.assertIn(f'data-record-view="{edit_url.replace("&", "&amp;")}">수정</button>', detail)
        self.assertIn(f'data-record-view="{back_path}">뒤로 가기</button>', detail)
        self.assertIn(f'action="{edit_url.replace("&", "&amp;")}"', edit)
        self.assertIn(f'data-record-view="{detail_url.replace("&", "&amp;")}">취소</button>', edit)
        self.assertTrue(save.committed)
        self.assertEqual(result.history[0].location, detail_url)
        self.assertIn("<dd>New Name</dd>", result.text)
        self.assertIn(f'data-record-view="{back_path}">뒤로 가기</button>', result.text)

    def test_trip_back_link_returns_directly_to_city_detail(self):
        connection = FakeConnection(FakeCursor(fetchone_result=self.trip))
        with patch("app.get_connection", return_value=connection):
            response = self.client.get(
                self.detail_url + "&from_location=8&location_origin_country=2",
            )

        back = (
            "/locations/8/edit?modal=detail&amp;from_country=2"
        )
        self.assertIn(f'data-record-view="{back}">뒤로 가기</button>', response.text)

    def test_modal_add_and_edit_redirect_to_saved_detail(self):
        for url, current_trip in ((self.add_url, None), (self.edit_url, self.trip)):
            with self.subTest(url=url):
                cursor = FakeCursor(fetchone_result=current_trip)
                cursor.lastrowid = 7
                saved = FakeConnection(cursor)
                updated = dict(self.trip, trip_name="New Name", stayed_day=3)
                with patch("app.get_connection", side_effect=[
                    saved, FakeConnection(FakeCursor(fetchone_result=updated)),
                ]):
                    response = self.client.post(url, data=self.form, follow_redirects=True)

                self.assertEqual(response.history[0].status_code, 303)
                self.assertEqual(response.history[0].location, self.detail_url)
                self.assertTrue(saved.committed)
                self.assertIn("<dd>New Name</dd>", response.text)
                self.assertIn("<dd>3</dd>", response.text)

    def test_modal_validation_keeps_entered_values(self):
        for url in (self.add_url, self.edit_url):
            with self.subTest(url=url):
                saved = FakeConnection(FakeCursor(fetchone_result=self.trip))
                with patch("app.get_connection", return_value=saved):
                    response = self.client.post(url, data=dict(self.form, out_date="2026-07-01"))

                self.assertEqual(response.status_code, 200)
                self.assertIn("시작일은 종료일보다 늦을 수 없습니다.", response.text)
                self.assertIn('name="trip_name" maxlength="100" value="New Name"', response.text)
                self.assertIn(f'action="{url}"', response.text)
                self.assertNotIn("<html", response.text)
                self.assertFalse(saved.committed)

    def test_modal_delete_soft_deletes_and_returns_no_content(self):
        cursor = FakeCursor()
        connection = FakeConnection(cursor)
        with patch("app.get_connection", return_value=connection):
            response = self.client.post("/trips/7/delete?modal=delete")

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.data, b"")
        query, params = next(row for row in cursor.executions if row[0].startswith("UPDATE trip_list"))
        self.assertIn("SET is_deleted = 1", query)
        self.assertEqual(params, (7,))
        self.assertTrue(connection.committed)


if __name__ == "__main__":
    unittest.main()
