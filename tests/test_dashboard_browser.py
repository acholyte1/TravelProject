"""Opt-in real browser check with a read-only synthetic dataset, no personal DB."""
import os
import shutil
import threading
import unittest
from backend_connections import mock_connection
from unittest.mock import MagicMock, patch

from flask import jsonify, redirect, request, url_for
from browser_server import browser_server
from app import app
from test_dashboard import fixture, trip, visit


@unittest.skipUnless(os.getenv("TRAVEL_TEST_DASHBOARD_BROWSER") == "1",
                     "opt-in dashboard browser tests")
class DashboardBrowserTests(unittest.TestCase):
    def test_desktop_and_mobile_filters(self):
        import pymysql
        from playwright.sync_api import sync_playwright, expect
        data = fixture()
        # The hidden trip must count as travel when included. LIFE is tested separately by 77.
        data["trips"][4]["trip_type"] = "TRIP"
        data["country_visits"][5]["purpose"] = "TRIP"
        data["trips"].append(trip(77, "1988-01-01", "9999-12-31", "N", kind="LIFE"))
        data["city_visits"].append(visit(77, 77, 21, 2, "1989-02-03", None, kind="LIFE"))
        options = {
            "trip": [{"id": t["id"],"name": t["name"] + (" (만년달력 숨김)" if t["visible"] == "N" else ""),"start_date": str(t["start"])} for t in data["trips"]],
            "country": [{"id": c["id"],"name": c["name"],"en": c["en"]} for c in data["countries"]],
            "location": [{"id": c["id"],"name": c["name"],"en": c["name"],"country_id": c["country_id"]} for c in data["cities"]],
            "country_visits": [{"trip_id": v["trip_id"],"id": v["id"]} for v in data["country_visits"]],
            "location_visits": [{"trip_id": v["trip_id"],"id": v["id"],"country_id": v["country_id"]} for v in data["city_visits"]],
        }

        def edit_country_fixture(country_id):
            detail_url = url_for("edit_country", country_id=country_id, modal="detail")
            edit_url = url_for("edit_country", country_id=country_id, modal="edit")
            if request.method == "POST":
                name = request.form["name"]
                next(c for c in data["countries"] if c["id"] == country_id)["name"] = name
                next(c for c in options["country"] if c["id"] == country_id)["name"] = name
                return redirect(detail_url, code=303)
            if request.args.get("modal") == "edit":
                return (f'<form data-record-title="국가 수정" method="post" action="{edit_url}">'
                        '<label>국가명<input name="name" type="text"></label>'
                        '<button type="submit">저장</button></form><div class="record-dialog-actions"></div>')
            return (f'<p>기존 국가 상세</p><div class="record-dialog-actions">'
                    f'<button data-record-view="{edit_url}">수정</button></div>')

        with mock_connection(return_value=MagicMock()), patch("repositories.stats.load_dashboard", return_value=data), \
             patch.dict(app.view_functions, {"travel_options": lambda: jsonify(options),
                 "edit_country": edit_country_fixture}):
            server = browser_server(app, threaded=True)
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                with sync_playwright() as playwright:
                    executable = os.getenv("TRAVEL_TEST_CHROMIUM_BIN") or shutil.which("chromium")
                    browser = playwright.chromium.launch(
                        executable_path=executable, args=["--no-sandbox"]) if executable else playwright.chromium.launch(channel="msedge")
                    try:
                        for viewport in ({"width": 1440, "height": 1000}, {"width": 390, "height": 844}):
                            page = browser.new_page(viewport=viewport)
                            errors = []
                            page.on("pageerror", lambda e: errors.append(str(e)))
                            url = f"http://127.0.0.1:{server.server_port}/dashboard"
                            with patch("repositories.stats.load_dashboard", side_effect=pymysql.OperationalError("fixture")) as failed:
                                self.assertEqual(page.goto(url + "?year=2024").status, 503)
                                expect(page.locator('select[name="year"]')).to_have_value("2024")
                                failed.assert_called_once()
                                self.assertIn("year=2024", page.url)
                            page.reload()
                            expect(page.locator('select[name="year"]')).to_have_value("2024")
                            page.goto(url)
                            expect(page.get_by_role("heading",name="여행 통계 대시보드")).to_be_visible()
                            year = page.locator('select[name="year"]')
                            hidden = page.get_by_label("만년달력 숨김 기록 포함")
                            expect(year.locator("option")).to_have_count(4)
                            hidden.check()
                            expect(year.locator('option[value="1989"]')).to_have_count(1)
                            expect(page.get_by_text("랭킹은 여행 ID 기준", exact=False)).to_be_visible()
                            expect(year.locator('option[value="1988"], option[value="9999"]')).to_have_count(0)
                            year.select_option("1989")
                            expect(page.locator(".dashboard-kpis strong")).to_have_text(["1", "1", "0", "0"])
                            hidden.uncheck()
                            expect(year).to_have_value("")
                            expect(year.locator("option")).to_have_count(4)
                            self.assertNotIn("year=", page.url)
                            year.select_option("2024")
                            hidden.check()
                            expect(year.locator('option[value="1989"]')).to_have_count(1)
                            expect(year).to_have_value("2024")
                            page.locator("#reset-filters").click()
                            expect(year.locator("option")).to_have_count(4)
                            expect(page.locator(".dashboard-kpis .kpi").nth(2).locator("strong")).to_have_text("5")
                            page.locator("#year-metric").select_option("days")
                            expect(page.locator('[data-year-metric="days"]')).to_be_visible()
                            page.locator("#rank-kind").select_option("city")
                            expect(page.locator('[data-rank-kind="city"]')).to_be_visible()
                            page.locator("#rating-kind").select_option("city")
                            expect(page.locator('[data-rating-kind="city"]')).to_be_visible()
                            page.locator('select[name="year"]').select_option("2024")
                            expect(page.locator(".dashboard-kpis .kpi").nth(2).locator("strong")).to_have_text("4")
                            expect(page.locator('[data-rank-kind="city"]')).to_be_visible()
                            page.get_by_label("국내 여행 제외").check()
                            expect(page.locator(".dashboard-kpis .kpi").nth(2).locator("strong")).to_have_text("3")
                            page.locator("#toggle").click()
                            expect(page.locator('[data-key="country"] .picker-trigger')).to_be_enabled()
                            page.locator('[data-key="country"] .picker-trigger').click()
                            page.locator('[data-key="country"] .choices input[value="2"]').check()
                            expect(page.locator(".dashboard-kpis .kpi").nth(2).locator("strong")).to_have_text("2")
                            page.locator('[data-key="country"] .choices input[value="3"]').check()
                            expect(page.locator(".dashboard-kpis .kpi").nth(2).locator("strong")).to_have_text("3")
                            page.locator('[data-key="country"] .mini-actions button').last.click()
                            page.locator("#reset-filters").click()
                            expect(page.locator(".dashboard-kpis .kpi").nth(2).locator("strong")).to_have_text("5")
                            expect(page.locator('select[name="year"]')).to_have_value("")
                            expect(page.get_by_label("국내 여행 제외")).not_to_be_checked()
                            page.locator('[data-key="trip"] .picker-trigger').click()
                            expect(page.locator('[data-key="trip"] .choices')).to_contain_text("인생 (만년달력 숨김)")
                            page.locator('[data-key="trip"] .choices input[value="5"]').check()
                            expect(page.get_by_text("선택한 숨김 여행 1건", exact=False)).to_be_visible()
                            expect(page.locator(".dashboard-kpis .kpi").nth(2).locator("strong")).to_have_text("0")
                            page.locator('[data-key="trip"] .mini-actions button').last.click()
                            page.get_by_label("만년달력 숨김 기록 포함").check()
                            expect(page.locator(".dashboard-kpis .kpi").nth(2).locator("strong")).to_have_text("1")
                            page.locator("#reset-filters").click()
                            expect(page.locator(".dashboard-kpis .kpi").nth(2).locator("strong")).to_have_text("5")
                            year.select_option("2024")
                            expect(page.locator(".dashboard-kpis strong").nth(2)).to_have_text("4")
                            page.locator("#rank-kind").select_option("country")
                            page.locator('[data-rank-kind="country"] button.record-name-button').first.click()
                            expect(page.get_by_text("기존 국가 상세")).to_be_visible()
                            page.evaluate("window.dashboardTestSentinel = 42")
                            page.get_by_role("button", name="수정", exact=True).click()
                            new_name = f"수정 일본 {viewport['width']}"
                            page.get_by_label("국가명", exact=True).fill(new_name)
                            page.get_by_role("button", name="저장", exact=True).click()
                            expect(page.get_by_text("기존 국가 상세")).to_be_visible()
                            expect(page.locator("#record-dialog")).to_be_visible()
                            expect(page.locator("#record-dialog")).not_to_have_attribute("aria-busy", "true")
                            expect(page.locator('[data-rank-kind="country"] button.record-name-button').first).to_have_text(new_name)
                            self.assertEqual(page.evaluate("window.dashboardTestSentinel"), 42)
                            expect(year).to_have_value("2024")
                            self.assertIn("year=2024", page.url)
                            expect(page.locator("#year-metric")).to_have_value("days")
                            expect(page.locator("#rank-kind")).to_have_value("country")
                            expect(page.locator("#rating-kind")).to_have_value("city")
                            page.locator("#record-dialog-close").click()
                            expect(page.locator("#record-dialog")).not_to_be_visible()
                            page.locator('[data-key="country"] .picker-trigger').click()
                            expect(page.locator('[data-key="country"] .choices')).to_contain_text(new_name)
                            self.assertFalse(errors, errors)
                            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
                            if os.getenv("DASHBOARD_SCREENSHOT_DIR"):
                                page.screenshot(path=os.path.join(os.environ["DASHBOARD_SCREENSHOT_DIR"],f"dashboard-{viewport['width']}.png"),full_page=True)
                            page.close()
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                worker.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
