import unittest
from unittest.mock import patch
import pymysql
from app import app
from test_dashboard import fixture
from test_dashboard_018 import data


class Dashboard018HTTP(unittest.TestCase):
    def test_padded_sentinel_is_rejected_before_trip_write(self):
        with patch.dict(app.config, TRAVEL_018_ENABLED=True), patch("app.get_connection") as connect:
            for path in ("/trips/add", "/trips/1/edit"):
                response = app.test_client().post(path, data={
                    "trip_name": "test", "trip_type": "LIFE",
                    "in_date": "2020-01-01", "out_date": " 9999-12-31 ",
                })
                self.assertEqual(response.status_code, 422)
            connect.assert_not_called()

    def test_ac04_region_selection_distinguishes_db_error_from_nonexistent(self):
        with patch.dict(app.config, TRAVEL_018_ENABLED=False):
            self.check_region_recovery('dashboard', fixture())

    def test_ac04_typed_dashboard_recovery(self):
        rows = data([], [])
        rows["regions"].append(dict(id=2, name="Europe"))
        with patch.dict(app.config, TRAVEL_018_ENABLED=True):
            self.check_region_recovery('dashboard_018', rows)

    def check_region_recovery(self, module, rows):
        client=app.test_client()
        with patch('app.get_connection', side_effect=pymysql.OperationalError('offline')):
            r=client.get('/dashboard?region_id=2&year=2024')
            self.assertEqual(r.status_code,503)
            self.assertIn('대륙 정보 확인 불가',r.text)
            self.assertNotIn('존재하지 않는 대륙',r.text)
            self.assertIn('value="2" selected',r.text)
        with patch('app.get_connection'), patch(module + '.load_dashboard',return_value=rows):
            r=client.get('/dashboard?region_id=2',headers={'X-Dashboard-Results':'1'})
            self.assertEqual(r.status_code,200)
            self.assertIn('data-regions=',r.text)
            self.assertIn('data-region="2"',r.text)
            self.assertNotIn('존재하지 않는 대륙',r.text)
            r=client.get('/dashboard?region_id=999')
            self.assertEqual(r.status_code,200)
            self.assertIn('존재하지 않는 대륙',r.text)
