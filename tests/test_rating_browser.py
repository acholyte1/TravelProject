"""Run unittest discovery with TRAVEL_TEST_MYSQL=1 and TRAVEL_TEST_EDGE=1.

Requires the disposable MySQL test setup from test_visit_mysql, Node.js,
the playwright npm package on the module path, and Microsoft Edge.
"""
import os
from pathlib import Path
import subprocess
from threading import Thread
import unittest

from werkzeug.serving import make_server
import test_visit_mysql as mysql


@unittest.skipUnless(os.getenv("TRAVEL_TEST_EDGE") == os.getenv("TRAVEL_TEST_MYSQL") == "1",
                     "opt-in Edge and MySQL test")
class RatingBrowserTest(unittest.TestCase):
    def test_admin_button_styles_in_edge(self):
        fixture = mysql.VisitMySQLTest()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        with fixture.connect(fixture.schema, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute("UPDATE trip_list SET in_date='2026-01-01',out_date='2026-01-03' WHERE trip_id=1")
            cur.execute("INSERT INTO trip_country_list(trip_id,country_id,in_date,out_date) "
                        "VALUES (1,1,'2026-01-01','2026-01-03')")
        server = make_server("127.0.0.1", 0, mysql.app)
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        subprocess.run(["node", str(Path(__file__).with_name("admin-buttons-edge.cjs")),
                        f"http://127.0.0.1:{server.server_port}"], check=True, timeout=180)

    def test_rating_in_edge(self):
        fixture = mysql.VisitMySQLTest()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        with fixture.connect(fixture.schema, autocommit=True) as conn, conn.cursor() as cur:
            for key in range(2, 17):
                cur.execute("INSERT INTO country_list(country_id,country_name) VALUES (%s,%s)",
                            (key, f"Country {key}"))
            cur.execute("INSERT INTO location_list(location_id,country_id,location_name) "
                        "VALUES (2,1,'Other city')")
            for key in range(1, 16):
                cur.execute("INSERT INTO trip_country_list(trip_id,country_id) VALUES (1,%s)", (key,))
            cur.execute("INSERT INTO trip_location_list(trip_id,country_id,location_id) VALUES (1,1,1)")

        # Read committed values independently, before returning each POST response.
        scores = {"country": [], "location": []}

        def observe(environ, start_response):
            response = mysql.app(environ, start_response)
            path = environ["PATH_INFO"]
            if environ["REQUEST_METHOD"] == "POST" and path.endswith("/score"):
                kind, key = path.split("/")[-3:-1]
                if kind in scores:
                    with fixture.connect(fixture.schema) as conn, conn.cursor() as cur:
                        cur.execute(f"SELECT {kind}_score FROM trip_{kind}_score "
                                    f"WHERE trip_{kind}_id=%s", (key,))
                        scores[kind].append((cur.fetchone() or (None,))[0])
            return response

        server = make_server("127.0.0.1", 0, observe)
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        subprocess.run(["node", str(Path(__file__).with_name("rating-edge.cjs")),
                        f"http://127.0.0.1:{server.server_port}/trips/1"], check=True, timeout=120)
        for kind, history in scores.items():
            self.assertEqual(history, [4, 8, None, 6, None, 5, 9, 9, None], kind)

    def test_travel_sort_in_edge(self):
        fixture = mysql.VisitMySQLTest()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        with fixture.connect(fixture.schema, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute("INSERT INTO country_list(country_id,country_name) VALUES (2,'Unrated'),(3,'Higher')")
            cur.execute("INSERT INTO location_list(location_id,country_id,location_name) VALUES (2,1,'Lower city')")
            for target, score in ((1, 7), (3, 9)):
                cur.execute("INSERT INTO trip_country_list(trip_id,country_id) VALUES (1,%s)", (target,))
                cur.execute("INSERT INTO trip_country_score(trip_country_id,country_score) VALUES (%s,%s)",
                            (cur.lastrowid, score))
            for target, score in ((1, 8), (2, 6)):
                cur.execute("INSERT INTO trip_location_list(trip_id,country_id,location_id) VALUES (1,1,%s)", (target,))
                cur.execute("INSERT INTO trip_location_score(trip_location_id,location_score) VALUES (%s,%s)",
                            (cur.lastrowid, score))
        server = make_server("127.0.0.1", 0, mysql.app)
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        subprocess.run(["node", str(Path(__file__).with_name("travel-sort-edge.cjs")),
                        f"http://127.0.0.1:{server.server_port}/travel"], check=True, timeout=120)

    def test_visit_details_in_edge(self):
        self.run_city_browser("visit-details-edge.cjs")

    def test_trip_urls_in_edge(self):
        self.run_city_browser("trip-urls-edge.cjs")

    def test_city_order_in_edge(self):
        self.run_city_browser("city-order-edge.cjs")

    def run_city_browser(self, script):
        fixture = mysql.VisitMySQLTest()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.seed_order()
        with fixture.connect(fixture.schema, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute("INSERT INTO trip_location_list(trip_id,country_id,location_id,location_in) "
                        "VALUES (1,1,6,'2026-01-03')")
            if script == "trip-urls-edge.cjs" and mysql.app.config["TRAVEL_018_ENABLED"]:
                from test_trip_urls import expand_url_fixture
                expand_url_fixture(conn)
        server = make_server("127.0.0.1", 0, mysql.app)
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        subprocess.run(["node", str(Path(__file__).with_name(script)),
                        f"http://127.0.0.1:{server.server_port}/trips/1"], check=True, timeout=120)
