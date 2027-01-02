"""Backend differential checks. No personal configuration or persistent DB."""
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from unittest.mock import patch
import zipfile

import pymysql

ROOT = Path(__file__).resolve().parents[1]
BASE = "a2fa622ca04429fc340c2931c01056398a3cd3b9"
BIN = Path("C:/Program Files/MySQL/MySQL Server 9.7/bin")


def snapshot():
    port, server, schema, password = json.load(sys.stdin)
    if not schema.startswith("travel_018_test_") or port == 3306:
        raise RuntimeError("Fixture required")
    real = pymysql.connect

    def restricted(**kwargs):
        if kwargs["host"] != "127.0.0.1" or kwargs["database"] != schema:
            raise RuntimeError("Target mismatch")
        con = real(**kwargs, port=port)
        with con.cursor() as cursor:
            cursor.execute("SELECT @@server_uuid")
            assert cursor.fetchone() == (server,)
        con.rollback()
        return con

    pymysql.connect = restricted
    os.environ.update(DB_HOST="127.0.0.1",DB_NAME=schema,DB_USER="root",DB_PASSWORD=password,
                      PYTHON_DOTENV_DISABLED="1")
    sys.path.insert(0,str(Path.cwd()))
    web_first = os.environ["WEB_FIRST"] == "1"
    if web_first:
        import app
    modules = set(sys.modules)
    from scripts.migrate_018 import gate
    import dashboard_018
    import review_018
    if Path("repositories/stats.py").exists():
        from repositories import stats
        assert dashboard_018.load_dashboard is stats.load_dashboard
        assert Path(stats.__file__).resolve() == Path.cwd() / "repositories/stats.py"
    with restricted(host="127.0.0.1", user="root", password=password, database=schema) as conn:
        def check_cursor(cursor):
            assert cursor.connection is conn
            return original(cursor)

        original = dashboard_018.load_dashboard
        with patch.object(dashboard_018, "load_dashboard", side_effect=check_cursor) as load, \
                patch.object(review_018, "prepare_reviews", wraps=review_018.prepare_reviews) as prepare, \
                patch.object(pymysql, "connect", side_effect=AssertionError("extra connection")) as extra, \
                patch.object(pymysql.connections.Connection, "connect", side_effect=AssertionError("driver")) as driver:
            decision = gate(conn)
            load.assert_called_once()
            prepare.assert_called_once()
            extra.assert_not_called()
            driver.assert_not_called()
    assert not ({"app", "db", "config"} & (set(sys.modules) - modules))
    import app
    import jinja2
    assert Path(app.__file__).resolve() == Path.cwd()/"app.py"
    for path in Path("templates").rglob("*.html"):
        jinja2.Environment().parse(path.read_text(encoding="utf8"))
    urls = ["/dashboard/reviews", "/dashboard", "/trips/1"]
    if not app.app.config["TRAVEL_018_REVIEW_ONLY"]:
        urls += ["/countries","/countries/1/edit?modal=detail","/countries/add",
                 "/locations","/locations/1/edit?modal=detail","/locations/add",
                 "/trips","/trips/1/edit","/trips/add","/trips/1/countries/1/locations",
                 "/calendar","/travel","/api/travel/options","/api/travel/search"]
    from flask import url_for
    result = {"rules": [], "gate": repr(decision)}
    with app.app.test_request_context():
        for rule in app.app.url_map.iter_rules():
            args = {key: 1 if conv.__class__.__name__ == "IntegerConverter" else "x"
                    for key, conv in rule._converters.items()}
            view = app.app.view_functions[rule.endpoint]
            result["rules"].append([rule.rule, rule.endpoint, view.__name__,
                                    sorted(rule.methods), url_for(rule.endpoint, **args)])

    trace = result["trace"] = []

    def observe(cls, name):
        original = getattr(cls, name)

        def record(self, *args, **kwargs):
            trace.append([type(self).__name__, name, repr(args), repr(kwargs)])
            return original(self, *args, **kwargs)

        setattr(cls, name, record)

    observe(pymysql.cursors.Cursor, "execute")
    for operation in ("commit", "rollback", "close"):
        observe(pymysql.connections.Connection, operation)
    client = app.app.test_client()
    for path in urls+["partial"]:
        r = client.get(path) if path!="partial" else client.get("/dashboard",headers={"X-Dashboard-Results":"1"})
        assert r.status_code == (503 if app.app.config["TRAVEL_018_REVIEW_ONLY"] and path!="/dashboard/reviews" else 200), (path,r.status_code)
        result[path] = [r.status_code,r.location,r.headers.get('Vary'),r.data.hex()]
    for day in ("2024-02-30","2024-02-29"," 9999-12-31 "):
        r=client.post("/dashboard/reviews",data=dict(kind="country",life_visit_id=1,ordinary_visit_id=2,
                                                     state="confirmed_duplicate",in_date=day))
        assert r.status_code == (422 if day.startswith(" ") else 303)
        result[day] = [r.status_code,r.location,r.headers.get("Vary"),r.data.hex()]
    if not app.app.config["TRAVEL_018_REVIEW_ONLY"]:
        # Do not mutate the shared seed. Invalid input must not reach a write.
        for resource, fields in (
            ("countries", dict(country_name="Japan", country_name_ko="일본")),
            ("locations", dict(location_name="Tokyo", location_name_ko="도쿄", country_id="1")),
        ):
            for action in ("add?modal=add", "1/edit?modal=edit"):
                for field, values in (
                    ("unlimited_visit_yn", ("-1", "-2", "abc", "1.5", "", "2147483648")),
                    ("visit_status", ("TEST", "trip", "", "TRIP", "STAY", "WANT")),
                ):
                    for value in values:
                        path = f"/{resource}/{action}"
                        before = len(trace)
                        response = client.post(path, data={**fields, field: value})
                        assert response.status_code == 200
                        events = trace[before:]
                        assert not any(event[1] == "commit" for event in events)
                        locked = any("GET_LOCK(" in event[2] for event in events)
                        assert locked == (resource == "countries" and action.startswith("1/"))
                        result[f"{path}-{field}-{value}"] = [response.status_code, response.data.hex()]
        r = client.get("/calendar", headers={"X-Calendar-Results": "1"})
        result["month"] = [r.status_code,r.headers.get("Vary"),r.data.hex()]
    print(json.dumps(result))


def compare(tmp, fixture):
    with fixture.conn.cursor() as cur:
        cur.execute("SELECT @@server_uuid")
        server = cur.fetchone()[0]
        cur.execute((ROOT/"migrations/019_trip_url.sql").read_text(encoding="utf8"))
    payload = json.dumps([pymysql.connect.disposable_port,server,fixture.schema,os.environ["DB_PASSWORD"]])
    archive = subprocess.check_output(["git","archive","--format=zip",BASE,"*.py","templates"],cwd=ROOT)
    old = tmp/"before"
    with zipfile.ZipFile(io.BytesIO(archive)) as files:
        assert files.comment.decode()==BASE
        files.extractall(old)
    for review in ("0","1"):
        for source,flag in ((old,None), (ROOT,None)):
            with fixture.conn.cursor() as c:
                c.execute("DELETE FROM trip_country_review")
            env = {k:os.environ[k] for k in ("SystemRoot","TEMP","TMP","PATH") if k in os.environ}
            env["TRAVEL_018_REVIEW_ONLY"]=review
            env["WEB_FIRST"]=review
            if flag:
                env["TRAVEL_018_ENABLED"]=flag
            child = subprocess.run([sys.executable,"-I","-B",str(Path(__file__).resolve()),"--snapshot"],
                                   input=payload,text=True,capture_output=True,timeout=60,cwd=source,env=env)
            if child.returncode:
                raise AssertionError(child.stderr[-650:])
            rows = json.loads(child.stdout)
            with fixture.conn.cursor() as cur:
                cur.execute("SELECT life_visit_id,ordinary_visit_id,state FROM trip_country_review ORDER BY 1,2")
                rows["reviews"] = cur.fetchall()
            if source==old:
                expected = rows
            else:
                for path in expected:
                    assert expected[path]==rows[path], (path,review,flag)
            print("MATCH", "baseline" if source==old else "current", "review",review,
                  "flag",flag,"rules",len(rows["rules"]),"SQL/transaction events",len(rows["trace"]),"entries",len(rows),"extra dates 303 303 422",flush=True)


def main():
    import run_regression as runner
    sys.path.insert(1,str(ROOT))
    with tempfile.TemporaryDirectory() as tmp, runner.private_mysql(Path(tmp),BIN):
        from test_018_expand_mysql import Test018ExpandMySQL
        fixture = Test018ExpandMySQL()
        try:
            fixture.setUp()
            fixture.prepare_review_fixture()
            compare(Path(tmp),fixture)
        finally:
            fixture.doCleanups()


if __name__=="__main__":
    if "--snapshot" in sys.argv:
        snapshot()
    else:
        main()
