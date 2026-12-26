import unittest
from unittest.mock import patch
import pymysql
from app import app
from test_dashboard import fixture


class Dashboard018HTTP(unittest.TestCase):
    def test_ac04_region_selection_distinguishes_db_error_from_nonexistent(self):
        client=app.test_client()
        with patch('app.get_connection', side_effect=pymysql.OperationalError('offline')):
            r=client.get('/dashboard?region_id=2&year=2024')
            self.assertEqual(r.status_code,503)
            self.assertIn('대륙 정보 확인 불가',r.text)
            self.assertNotIn('존재하지 않는 대륙',r.text)
            self.assertIn('value="2" selected',r.text)
        with patch('app.get_connection'), patch('dashboard.load_dashboard',return_value=fixture()):
            r=client.get('/dashboard?region_id=2',headers={'X-Dashboard-Results':'1'})
            self.assertEqual(r.status_code,200)
            self.assertIn('data-regions=',r.text)
            self.assertIn('data-region="2"',r.text)
            self.assertNotIn('존재하지 않는 대륙',r.text)
            r=client.get('/dashboard?region_id=999')
            self.assertEqual(r.status_code,200)
            self.assertIn('존재하지 않는 대륙',r.text)
