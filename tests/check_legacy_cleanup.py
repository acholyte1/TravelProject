"""Stage 4 differential checks. No personal configuration or persistent DB."""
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
BASE = "4fab209fff6b7385df0a205c8375ed8019941eee"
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
    result = {}
    client = app.app.test_client()
    for path in urls+["partial"]:
        r = client.get(path) if path!="partial" else client.get("/dashboard",headers={"X-Dashboard-Results":"1"})
        assert r.status_code == (503 if app.app.config["TRAVEL_018_REVIEW_ONLY"] and path!="/dashboard/reviews" else 200), (path,r.status_code)
        result[path] = [r.status_code,r.location,re.sub(r'>\s+<','><',r.text)]
    for day in ("2024-02-30","2024-02-29"," 9999-12-31 "):
        r=client.post("/dashboard/reviews",data=dict(kind="country",life_visit_id=1,ordinary_visit_id=2,
                                                     state="confirmed_duplicate",in_date=day))
        assert r.status_code == (422 if day.startswith(" ") else 303)
        result[day] = [r.status_code,r.location]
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
        for source,flag in ((old,"1"), (ROOT,None), (ROOT,"0"), (ROOT,"1")):
            with fixture.conn.cursor() as c:
                c.execute("DELETE FROM trip_country_review")
            env = {k:os.environ[k] for k in ("SystemRoot","TEMP","TMP","PATH") if k in os.environ}
            env["TRAVEL_018_REVIEW_ONLY"]=review
            if flag:
                env["TRAVEL_018_ENABLED"]=flag
            child = subprocess.run([sys.executable,"-I","-B",str(Path(__file__).resolve()),"--snapshot"],
                                   input=payload,text=True,capture_output=True,timeout=60,cwd=source,env=env)
            if child.returncode:
                raise AssertionError(child.stderr[-650:])
            rows = json.loads(child.stdout)
            if source==old:
                expected = rows
            else:
                for path in expected:
                    assert expected[path]==rows[path], (path,review,flag)
            print("MATCH", "baseline" if source==old else "current", "review",review,
                  "flag",flag,"responses",len(rows),"extra dates 303 303 422",flush=True)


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
