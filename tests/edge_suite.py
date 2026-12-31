"""Required standalone Edge checks. Caller owns private_mysql and the app mode."""
from contextlib import contextmanager, ExitStack
from pathlib import Path
import subprocess
from threading import Thread

ROOT = Path(__file__).resolve().parents[1]
CASES = {
    "city-period": (None, [1280]),
    "detail-close": ("/", [1440, 390, 320]),
    "calendar-filters": ("/calendar", [1280, 375, 320]),
    "travel-filters": ("/travel", [1280, 375, 320]),
}


@contextmanager
def server_url(path):
    from werkzeug.serving import make_server
    from test_visit_mysql import VisitMySQLTest, app

    fixture = VisitMySQLTest()
    with ExitStack() as cleanup:
        cleanup.callback(fixture.doCleanups)
        fixture.setUp()
        with fixture.connect(fixture.schema, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute("INSERT INTO region_list VALUES (1,'Region','대륙')")
            cur.execute("UPDATE trip_list SET in_date='2025-05-01',out_date='2025-05-05',"
                        "trip_type='TRIP',calendar_visible_yn='Y',stayed_day=4")
            cur.execute("DELETE FROM location_list")
            cur.execute("DELETE FROM country_list")
            for i in range(1, 5):
                trip = 1 if i <= 2 else 2
                cur.execute("INSERT INTO country_list(country_id,country_name,region_id) VALUES (%s,%s,1)",
                            (i, f"Country {i}"))
                cur.execute("INSERT INTO location_list(location_id,country_id,location_name,region_id) "
                            "VALUES (%s,%s,%s,1)", (i, i, f"City {i}"))
                cur.execute("INSERT INTO trip_country_list(trip_id,country_id,in_date,out_date,stayed_day)"
                            " VALUES (%s,%s,'2025-05-01','2025-05-05',4)", (trip, i))
                cur.execute("INSERT INTO trip_location_list(trip_id,country_id,location_id,trip_country_id,"
                            "location_in,location_out,stayed_day) VALUES (%s,%s,%s,%s,'2025-05-01','2025-05-05',4)",
                            (trip, i, i, cur.lastrowid))
        client = app.test_client()
        if len(client.get("/api/travel/search").get_json()["items"]) != 8:
            raise RuntimeError("Unexpected synthetic search results")
        if client.get("/calendar?month=5").status_code != 200:
            raise RuntimeError("Calendar fixture not ready")
        server = make_server("127.0.0.1", 0, app, threaded=True)
        cleanup.callback(server.server_close)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cleanup.callback(thread.join)
        cleanup.callback(server.shutdown)
        yield f"http://127.0.0.1:{server.server_port}{path}"


def check_output(name, code, output):
    completed = [int(line.split()[1]) for line in output.splitlines() if line.startswith("EDGE_OK ")]
    if code != 0 or completed != CASES[name][1]:
        raise RuntimeError(f"{name}: exit={code}, completed={completed}")


def run_case(name):
    path, _ = CASES[name]
    with ExitStack() as stack:
        args = ["node", str(ROOT / "tests" / (name + "-edge.cjs"))]
        if path:
            args.append(stack.enter_context(server_url(path)))
        with subprocess.Popen(args, cwd=ROOT, stdout=subprocess.PIPE, encoding="utf8") as proc:
            try:
                output, _ = proc.communicate(timeout=180)
            except subprocess.TimeoutExpired:
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], timeout=15, check=True)
                raise
        print(output, flush=True)
        check_output(name, proc.returncode, output)
