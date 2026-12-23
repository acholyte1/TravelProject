"""Opt-in real browser check with a read-only synthetic dataset, no personal DB."""
import os
import shutil
import threading
import unittest
from unittest.mock import MagicMock, patch

from flask import jsonify
from werkzeug.serving import make_server
from app import app
from test_dashboard import fixture


@unittest.skipUnless(os.getenv("TRAVEL_TEST_DASHBOARD_BROWSER") == "1",
                     "opt-in dashboard browser tests")
class DashboardBrowserTests(unittest.TestCase):
    def test_desktop_and_mobile_filters(self):
        from playwright.sync_api import sync_playwright, expect
        data = fixture()
        options = {
            "trip": [{"id": t["id"],"name": t["name"],"start_date": str(t["start"])} for t in data["trips"]],
            "country": [{"id": c["id"],"name": c["name"],"en": c["en"]} for c in data["countries"]],
            "location": [{"id": c["id"],"name": c["name"],"en": c["name"],"country_id": c["country_id"]} for c in data["cities"]],
            "country_visits": [{"trip_id": v["trip_id"],"id": v["id"]} for v in data["country_visits"]],
            "location_visits": [{"trip_id": v["trip_id"],"id": v["id"],"country_id": v["country_id"]} for v in data["city_visits"]],
        }

        with patch("app.get_connection", return_value=MagicMock()), patch("dashboard.load_dashboard", return_value=data), \
             patch.dict(app.view_functions, {"travel_options": lambda: jsonify(options),
                 "edit_country": lambda country_id: '<p>기존 국가 상세</p><div class="record-dialog-actions"></div>'}):
            server = make_server("127.0.0.1", 0, app, threaded=True)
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
                            page.goto(f"http://127.0.0.1:{server.server_port}/dashboard")
                            expect(page.get_by_role("heading",name="여행 통계 대시보드")).to_be_visible()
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
                            page.locator("#rank-kind").select_option("country")
                            page.locator('[data-rank-kind="country"] button.record-name-button').first.click()
                            expect(page.get_by_text("기존 국가 상세")).to_be_visible()
                            page.locator("#record-dialog-close").click()
                            expect(page.locator("#record-dialog")).not_to_be_visible()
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
