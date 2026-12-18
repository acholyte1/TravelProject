import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import pymysql

from app import app
from test_locations import FakeConnection, FakeCursor


class CountryModalTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.country = {
            "country_id": 1,
            "country_name": "Japan",
            "country_name_ko": "일본",
            "visit_status": "TRIP",
            "visit_count": 1,
            "region_id": 2,
        }
        self.regions = [{"region_id": 2, "region_name_ko": "아시아"}]
        self.detail_url = "/countries/1/edit?modal=detail"
        self.edit_url = "/countries/1/edit?modal=edit"
        self.add_url = "/countries/add?modal=add"
        self.form = {
            "country_name": " Japan ",
            "country_name_ko": " 일본 ",
            "visit_status": "STAY",
            "visit_count": "3",
            "region_id": "2",
        }

    def connection(self, records, *, locations=None, total=None):
        results = [self.regions] if locations is None else [locations, self.regions]
        if locations is not None:
            records = [*records, {"total": len(locations) if total is None else total}]
        return FakeConnection(FakeCursor(records, results))

    def test_list_opens_country_detail_and_keeps_search_and_sort(self):
        row = dict(self.country, country_name="일본", region_name="아시아")
        cursor = FakeCursor(fetchall_results=[self.regions, [row]])
        with patch("app.get_connection", return_value=FakeConnection(cursor)):
            response = self.client.get("/countries?country_name=Japan&sort=visit_count&direction=asc")

        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('data-record-view="/countries/1/edit?modal=detail">일본</button>', html)
        self.assertIn('<dialog id="record-dialog"', html)
        self.assertIn(f'data-record-view="{self.add_url}">국가 추가</a>', html)
        self.assertIn('name="country_name" value="Japan"', html)
        self.assertIn('name="sort" value="visit_count"', html)
        self.assertNotIn("<th>작업</th>", html)
        query, params = cursor.executions[-1]
        self.assertIn("ORDER BY vc.visit_count ASC", query)
        self.assertEqual(params, ["%Japan%", "%Japan%"])

    def test_detail_and_edit_fragments_link_back_to_each_other(self):
        edit_connection = self.connection([self.country])
        with patch("app.get_connection", side_effect=[
            self.connection([self.country], locations=[]), edit_connection,
        ]):
            detail = self.client.get(self.detail_url).get_data(as_text=True)
            edit = self.client.get(self.edit_url).get_data(as_text=True)

        for value in ("Japan", "일본", "여행", "아시아"):
            self.assertIn(f"<dd>{value}</dd>", detail)
        self.assertIn(f'data-record-view="{self.edit_url}"', detail)
        self.assertIn('class="record-dialog-actions"', detail)
        self.assertIn(f'action="{self.edit_url}"', edit)
        self.assertIn('data-name-check="/countries/1/edit/check-name"', edit)
        self.assertIn('class="record-dialog-actions"', edit)
        self.assertIn('<button type="submit" class="admin-button admin-button--primary">저장</button>', edit)
        self.assertIn(f'data-record-view="{self.detail_url}">취소</button>', edit)
        self.assertIn('name="country_name" value="Japan"', edit)
        for html in (detail, edit):
            self.assertLess(html.index("국가명 (한글)"), html.index("국가명 (영문)"))
        self.assertNotIn("<html", edit)
        self.assertIn("등록된 도시가 없습니다.", detail)
        self.assertFalse(any("location_list" in sql for sql, _ in edit_connection.test_cursor.executions))

    def test_detail_lists_only_cities_belonging_to_country(self):
        connection = self.connection([self.country], locations=[
            {"location_id": 6, "location_name": "Osaka", "visit_status": "WANT", "visit_count": 0},
            {"location_id": 7, "location_name": "도쿄", "visit_status": "TRIP", "visit_count": 3},
        ])
        with patch("app.get_connection", return_value=connection):
            response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("<table>", html)
        self.assertIn('role="tablist" aria-label="국가 관련 기록"', html)
        self.assertIn('id="country-panel-trips" aria-labelledby="country-tab-trips" hidden', html)
        self.assertIn('<th scope="col">도시명</th>', html)
        self.assertIn('<th scope="col">방문 상태</th>', html)
        self.assertIn('<th scope="col">방문 횟수</th>', html)
        self.assertIn('/locations/6/edit?modal=detail&amp;from_country=1">Osaka</button>', html)
        self.assertIn('/locations/7/edit?modal=detail&amp;from_country=1">도쿄</button>', html)
        self.assertIn("<td>방문 희망</td>", html)
        self.assertIn("<td>3</td>", html)
        self.assertNotIn("등록된 도시가 없습니다.", html)
        query, params = connection.test_cursor.executions[2]
        self.assertIn("COALESCE(NULLIF(location_name_ko, ''), location_name)", query)
        self.assertIn("FROM location_list JOIN location_visit_count_view vc USING (location_id) WHERE country_id = %s ORDER BY location_name, location_id", query)
        self.assertIn("LIMIT %s OFFSET %s", query)
        self.assertEqual(params, (1, 5, 0))

    def test_detail_searches_both_names_and_keeps_search_in_page_links(self):
        connection = self.connection([self.country], locations=[
            {"location_id": 7, "location_name": "도쿄", "visit_status": "TRIP", "visit_count": 3},
        ], total=6)
        with patch("app.get_connection", return_value=connection):
            response = self.client.get("/countries/1/edit", query_string={
                "modal": "detail", "city_name": " Tokyo ", "city_page": 20,
            })

        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('name="city_name" value="Tokyo"', html)
        self.assertIn("<span>2 / 2</span>", html)
        self.assertIn("city_name=Tokyo&amp;city_page=1", html)
        self.assertIn("from_country=1&amp;city_name=Tokyo&amp;city_page=2", html)
        count, page = connection.test_cursor.executions[1:3]
        for sql, _ in (count, page):
            self.assertIn("LOCATE(%s, location_name) > 0 OR LOCATE(%s, location_name_ko) > 0", sql)
        self.assertEqual(count[1], (1, "Tokyo", "Tokyo"))
        self.assertEqual(page[1], (1, "Tokyo", "Tokyo", 5, 5))

    def test_detail_keeps_search_when_no_cities_match(self):
        connection = self.connection([self.country], locations=[])
        with patch("app.get_connection", return_value=connection):
            response = self.client.get(self.detail_url + "&city_name=Missing")

        html = response.get_data(as_text=True)
        self.assertIn("검색 조건에 맞는 도시가 없습니다.", html)
        self.assertIn('name="city_name" value="Missing"', html)
        self.assertNotIn('aria-label="등록된 도시 페이지"', html)

    def test_trips_tab_loads_active_trips_linked_to_country_and_keeps_city_state(self):
        cursor = FakeCursor([self.country], [[
            {"trip_id": 7, "trip_name": "봄 여행", "in_date": "2026-04-01", "out_date": "2026-04-05"},
        ], self.regions])
        with patch("app.get_connection", return_value=FakeConnection(cursor)):
            response = self.client.get(self.detail_url + "&country_tab=trips&city_name=Tokyo&city_page=2")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('/trips/7?modal=detail&amp;from_country=1&amp;city_name=Tokyo&amp;city_page=2">봄 여행</button>', html)
        self.assertIn("<td>2026-04-01</td>", html)
        self.assertIn("<td>2026-04-05</td>", html)
        self.assertNotIn("도시 체류 기간", html)
        self.assertIn("country_tab=cities&amp;city_name=Tokyo&amp;city_page=2", html)
        self.assertIn('id="country-panel-cities" aria-labelledby="country-tab-cities" hidden', html)
        query, params = cursor.executions[1]
        self.assertIn("WHERE t.is_deleted = 0 AND tc.country_id = %s", query)
        self.assertIn("JOIN trip_country_list tc ON tc.trip_id = t.trip_id", query)
        self.assertEqual(params, (1,))
        self.assertFalse(any("location_list" in sql for sql, _ in cursor.executions))

    def test_trips_tab_shows_empty_state(self):
        cursor = FakeCursor([self.country], [[], self.regions])
        with patch("app.get_connection", return_value=FakeConnection(cursor)):
            response = self.client.get(self.detail_url + "&country_tab=trips")

        self.assertIn("연결된 여행이 없습니다.", response.get_data(as_text=True))

    def test_country_opened_from_city_shows_basic_information_and_back(self):
        cursor = FakeCursor([self.country], [self.regions])
        with patch("app.get_connection", return_value=FakeConnection(cursor)):
            response = self.client.get(
                self.detail_url + "&return_location=7&location_origin_country=2&city_name=Tokyo&city_page=3",
            )

        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('data-record-title="국가 상세"', html)
        self.assertIn("<dd>일본</dd>", html)
        self.assertNotIn("연결된 여행", html)
        self.assertIn('/locations/7/edit?modal=detail&amp;from_country=2&amp;city_name=Tokyo&amp;city_page=3">뒤로 가기</button>', html)
        self.assertNotIn('role="tablist"', html)
        self.assertFalse(any("location_list" in sql for sql, _ in cursor.executions))

    def test_modal_save_commits_and_redirects_to_updated_detail(self):
        connection = self.connection([{"acquired": 1}, self.country, None, {"region_id": 2}])
        updated = dict(self.country, visit_status="STAY", visit_count=3)
        with patch("app.get_connection", side_effect=[connection, self.connection([updated], locations=[])]):
            response = self.client.post(self.edit_url, data=self.form, follow_redirects=True)

        redirect = response.history[0]
        self.assertEqual(redirect.status_code, 303)
        self.assertEqual(parse_qs(urlsplit(redirect.location).query), {"modal": ["detail"]})
        self.assertTrue(connection.committed)
        self.assertIn("UPDATE country_list", connection.test_cursor.executions[-1][0])
        self.assertEqual(connection.test_cursor.executions[-1][1], ("Japan", "일본", "STAY", "N", "N", 2, 1))
        html = response.get_data(as_text=True)
        self.assertIn("<dd>체류</dd>", html)
        self.assertIn("<dd>3</dd>", html)

    def test_unlimited_country_edit_preserves_null(self):
        country = dict(self.country, visit_count=None, unlimited_visit_yn="Y")
        with patch("app.get_connection", return_value=self.connection([country])):
            html = self.client.get(self.edit_url).get_data(as_text=True)
        self.assertIn('name="unlimited_visit_yn" value="Y" checked', html)
        self.assertNotIn('name="visit_count"', html)
        connection = self.connection([{"acquired": 1}, country, None, {"region_id": 2}])
        data = dict(self.form, unlimited_visit_yn="Y")
        del data["visit_count"]
        with patch("app.get_connection", return_value=connection):
            response = self.client.post(self.edit_url, data=data)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(connection.test_cursor.executions[-1][1],
                         ("Japan", "일본", "STAY", "Y", "Y", 2, 1))
        self.assertTrue(connection.committed)

    def test_invalid_unlimited_flag_does_not_write(self):
        for value in ("-1", "-2", "abc", "1.5", "", "2147483648"):
            with self.subTest(value=value):
                connection = self.connection([])
                with patch("app.get_connection", return_value=connection):
                    response = self.client.post(self.add_url, data=dict(self.form, unlimited_visit_yn=value))
                self.assertIn("무제한 방문 여부를 확인", response.get_data(as_text=True))
                self.assertFalse(connection.committed)
                self.assertFalse(any("INSERT" in sql for sql, _ in connection.test_cursor.executions))

    def test_invalid_visit_status_rejected_on_add_and_edit(self):
        for url in (self.add_url, self.edit_url):
            for status in ("TEST", "trip", "", None):
                with self.subTest(url=url, status=status):
                    data = dict(self.form)
                    if status is None:
                        del data["visit_status"]
                    else:
                        data["visit_status"] = status
                    records = [] if url == self.add_url else [{"acquired": 1}, self.country]
                    connection = self.connection(records)
                    with patch("app.get_connection", return_value=connection):
                        response = self.client.post(url, data=data)
                    self.assertEqual(response.status_code, 200)
                    self.assertIn("방문 상태를 선택해 주세요.", response.get_data(as_text=True))
                    self.assertFalse(connection.committed)
                    self.assertFalse(any(
                        sql.startswith(("INSERT ", "UPDATE "))
                        for sql, _ in connection.test_cursor.executions
                    ))

    def test_valid_visit_status_saved_on_add_and_edit(self):
        for url in (self.add_url, self.edit_url):
            for status in ("TRIP", "STAY", "WANT"):
                with self.subTest(url=url, status=status):
                    data = dict(self.form, visit_status=status, visit_count="0" if status == "WANT" else "3")
                    records = [{"acquired": 1}, None, {"region_id": 2}] if url == self.add_url else [{"acquired": 1}, self.country, None, {"region_id": 2}]
                    connection = self.connection(records)
                    connection.test_cursor.lastrowid = 41
                    with patch("app.get_connection", return_value=connection):
                        response = self.client.post(url, data=data)
                    self.assertEqual(response.status_code, 303)
                    self.assertTrue(connection.committed)
                    sql, params = connection.test_cursor.executions[-1]
                    self.assertTrue(sql.startswith("INSERT " if url == self.add_url else "UPDATE "))
                    self.assertEqual(params[2], status)

    def test_duplicate_keeps_modal_form_and_submitted_values(self):
        connection = self.connection([{"acquired": 1}, self.country, {"country_id": 3}])
        with patch("app.get_connection", return_value=connection):
            response = self.client.post(self.edit_url, data=self.form)

        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("이미 등록된 국가입니다.", html)
        self.assertNotIn('name="visit_count"', html)
        self.assertIn(f'action="{self.edit_url}"', html)
        query, params = connection.test_cursor.executions[2]
        self.assertIn("(country_name = %s OR country_name_ko = %s) AND country_id <> %s", query)
        self.assertEqual(params, ("Japan", "일본", 1))
        self.assertFalse(connection.committed)

    def test_duplicate_detected_by_database_rolls_back_modal_save(self):
        connection = self.connection([{"acquired": 1}, self.country, None, {"region_id": 2}])
        cursor = connection.test_cursor
        with (
            patch("app.get_connection", return_value=connection),
            patch.object(
                cursor, "execute",
                side_effect=[None, None, None, None, pymysql.err.IntegrityError(1062), None],
            ),
            patch.object(connection, "rollback", create=True) as rollback,
        ):
            response = self.client.post(self.edit_url, data=self.form)

        self.assertIn("이미 등록된 국가입니다.", response.get_data(as_text=True))
        rollback.assert_called_once_with()
        self.assertFalse(connection.committed)

    def test_direct_edit_still_returns_to_list_after_save(self):
        with patch("app.get_connection", side_effect=[
            self.connection([self.country]), self.connection([{"acquired": 1}, self.country, None, {"region_id": 2}]),
        ]):
            page = self.client.get("/countries/1/edit").get_data(as_text=True)
            response = self.client.post("/countries/1/edit", data=self.form)

        self.assertIn('<form method="post" action="/countries/1/edit" data-name-check="/countries/1/edit/check-name">', page)
        self.assertIn('<button type="submit">저장</button>', page)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/countries")

    def test_missing_country_returns_not_found(self):
        with patch("app.get_connection", return_value=self.connection([None])):
            response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, 404)

    def test_add_modal_loads_form_and_duplicate_keeps_entered_values(self):
        duplicate = self.connection([{"acquired": 1}, {"country_id": 1}])
        with patch("app.get_connection", side_effect=[self.connection([]), duplicate]):
            form = self.client.get(self.add_url).get_data(as_text=True)
            response = self.client.post(self.add_url, data=self.form)

        self.assertIn('data-record-title="국가 추가"', form)
        self.assertIn('data-name-check="/countries/add/check-name"', form)
        self.assertLess(form.index("국가명 (한글)"), form.index("국가명 (영문)"))
        self.assertIn(f'action="{self.add_url}"', form)
        self.assertIn('value="TRIP" selected', form)
        self.assertNotIn("<html", form)
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("이미 등록된 국가입니다.", html)
        self.assertIn('name="country_name_ko" value=" 일본 "', html)
        query, params = duplicate.test_cursor.executions[1]
        self.assertIn("WHERE (country_name = %s OR country_name_ko = %s)", query)
        self.assertEqual(params, ("Japan", "일본"))
        self.assertFalse(any("INSERT" in sql for sql, _ in duplicate.test_cursor.executions))
        self.assertFalse(duplicate.committed)

    def test_modal_add_redirects_to_new_country_detail(self):
        connection = self.connection([{"acquired": 1}, None, {"region_id": 2}])
        connection.test_cursor.lastrowid = 41
        new_country = dict(self.country, country_id=41, visit_count=3, visit_status="STAY")
        with patch("app.get_connection", side_effect=[connection, self.connection([new_country], locations=[])]):
            response = self.client.post(self.add_url, data=self.form, follow_redirects=True)

        redirect = response.history[0]
        self.assertEqual(redirect.status_code, 303)
        self.assertEqual(redirect.location, "/countries/41/edit?modal=detail")
        self.assertTrue(connection.committed)
        self.assertIn("INSERT INTO country_list", connection.test_cursor.executions[-1][0])
        self.assertIn("<dd>41</dd>", response.get_data(as_text=True))

    def test_direct_add_still_returns_to_list_after_save(self):
        connection = self.connection([None, {"region_id": 2}])
        with patch("app.get_connection", side_effect=[self.connection([]), connection]):
            page = self.client.get("/countries/add").get_data(as_text=True)
            response = self.client.post("/countries/add", data=dict(self.form, country_name_ko="  "))

        self.assertIn('<form method="post" action="/countries/add" data-name-check="/countries/add/check-name">', page)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/countries")
        self.assertEqual(connection.test_cursor.executions[0][1], ("Japan", None))
        self.assertEqual(connection.test_cursor.executions[2][1][:2], ("Japan", None))

    def test_country_add_wait_timeout_keeps_form_without_inserting(self):
        connection = self.connection([{"acquired": 0}])
        with patch("app.get_connection", return_value=connection):
            response = self.client.post(self.add_url, data=self.form)

        self.assertIn("다른 국가를 등록 중입니다.", response.get_data(as_text=True))
        self.assertFalse(connection.committed)
        self.assertTrue(connection.closed)

    def test_check_name_uses_each_language_and_ignores_whitespace(self):
        for query, expected in (
            ({"name": " Japan ", "name_ko": " "}, ("Japan", None)),
            ({"name_ko": " 일본 "}, (None, "일본")),
        ):
            with self.subTest(query=query):
                connection = self.connection([{"country_id": 1}])
                with patch("app.get_connection", return_value=connection):
                    response = self.client.get("/countries/add/check-name", query_string=query)

                self.assertEqual(response.json, {"duplicate": True})
                self.assertEqual(connection.test_cursor.executions[0][1], expected)
                self.assertEqual(len(connection.test_cursor.executions), 1)
                self.assertTrue(connection.closed)

    def test_empty_name_check_skips_database(self):
        with patch("app.get_connection") as connect:
            response = self.client.get("/countries/add/check-name?name=%20")

        self.assertEqual(response.json, {"duplicate": False})
        connect.assert_not_called()

    def test_edit_name_check_excludes_current_country(self):
        connection = self.connection([None])
        with patch("app.get_connection", return_value=connection):
            response = self.client.get("/countries/1/edit/check-name", query_string={
                "name": "Japan", "name_ko": "일본",
            })

        self.assertEqual(response.json, {"duplicate": False})
        query, params = connection.test_cursor.executions[0]
        self.assertIn("AND country_id <> %s", query)
        self.assertEqual(params, ("Japan", "일본", 1))
