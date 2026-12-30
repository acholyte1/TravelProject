"""Run the historical DB guard only in an isolated interpreter."""
from pathlib import Path
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import zipfile

import pymysql

BASE = "c41b8a09d2574fc1622bb286c2f3e5fe1cc7e499"
ROOT = Path(__file__).resolve().parents[1]


def archive_to(root, *, minimal=False):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, timeout=30)
    try:
        if git("rev-parse", "--verify", BASE+"^{commit}").decode().strip() != BASE:
            raise ValueError("Missing baseline")
        paths = ("db.py","config.py","app.py","tests/test_018_expand_mysql.py")
        blob = git("-c","core.autocrlf=false","archive", "--format=zip", BASE, *(paths if minimal else ()))
        with zipfile.ZipFile(io.BytesIO(blob)) as files:
            names = files.namelist()
            if files.comment.decode() != BASE or files.testzip() or len(set(n.casefold() for n in names)) != len(names):
                raise ValueError("Archive verification")
            for name in names:
                if not (root/name).resolve().is_relative_to(root.resolve()) or ".." in Path(name).parts:
                    raise ValueError("Archive path")
            for name in paths:
                if files.read(name) != git("show", BASE+":"+name):
                    raise ValueError("Archive file mismatch: "+name)
            files.extractall(root)
        print("BASE", BASE, "archive sha256", hashlib.sha256(blob).hexdigest())
    except Exception as exc:
        raise RuntimeError("ENV_ERROR baseline archive") from exc


def probe(conn, allow=False):
    port = getattr(pymysql.connect, "disposable_port", None)
    if not port or port == 3306:
        raise RuntimeError("ENV_ERROR disposable server required")
    with conn.cursor() as c:
        c.execute("SELECT DATABASE(),@@port,@@server_uuid,@@datadir,VERSION()")
        identity = c.fetchone()
    if identity[1] != port or not identity[0].startswith("travel_018_test_"):
        raise RuntimeError("ENV_ERROR unexpected target")
    with tempfile.TemporaryDirectory() as tmp:
        archive_to(Path(tmp), minimal=True)
        env = {k:os.environ[k] for k in ("SystemRoot","TEMP","TMP","PATH") if k in os.environ}
        try:
            result = subprocess.run([sys.executable,"-I","-B",str(Path(__file__).resolve()),"--child"],
                cwd=tmp, env=env, capture_output=True, text=True, timeout=30,
                input=json.dumps([identity,os.environ["DB_PASSWORD"],allow]))
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("RUNNER_ERROR legacyGuard timeout") from exc
        if result.returncode or result.stdout.splitlines() != ["LEGACY_OK"]:
            reason = {2:"ENV_ERROR",3:"REGRESSION_FAILURE"}.get(result.returncode,"RUNNER_ERROR")
            raise RuntimeError(reason+" legacyGuard "+result.stderr[:120])
        print("legacyGuard", "original accepted" if allow else "converted rejected 1644", flush=True)


def child():
    target, password, allow = json.load(sys.stdin)
    schema, port = target[:2]
    args = dict(host="127.0.0.1",user="root",password=password,database=schema)
    if port == 3306 or not schema.startswith("travel_018_test_") or any(k in sys.modules for k in ("app","db","config")):
        raise RuntimeError("child context")
    os.environ.update(DB_HOST=args["host"], DB_USER=args["user"], DB_PASSWORD=password, DB_NAME=schema,
                      PYTHON_DOTENV_DISABLED="1", TRAVEL_018_ENABLED="0", TRAVEL_018_REVIEW_ONLY="0")
    real = pymysql.connect
    opened = []

    def restricted(**kwargs):
        if kwargs != args:
            raise RuntimeError("unexpected arguments")
        con = real(**args,port=port,connect_timeout=3,read_timeout=5,write_timeout=5)
        opened.append(con)
        with con.cursor() as c:
            c.execute("SELECT DATABASE(),@@port,@@server_uuid,@@datadir,VERSION()")
            if list(c.fetchone()) != target:
                raise RuntimeError("identity")
        con.rollback()
        return con

    pymysql.connect = restricted
    sys.path.insert(0,str(Path.cwd()))
    import config
    import db
    for mod in (config,db):
        if Path(mod.__file__).resolve() != Path.cwd()/(mod.__name__+".py"):
            raise RuntimeError("module path")
    try:
        with db.get_connection():
            assert allow
    except db.MigratedDatabaseError as exc:
        assert not allow and exc.args[0] == 1644
    assert len(opened)==1 and not opened[0].open
    print("LEGACY_OK")


def smoke():
    import run_regression as runner
    from uuid import uuid4
    with tempfile.TemporaryDirectory() as tmp, runner.private_mysql(Path(tmp),Path("C:/Program Files/MySQL/MySQL Server 9.7/bin")):
        for ddl in ("","migration_018_state(stage VARCHAR(32))","trip_list(trip_type INT)"):
            with pymysql.connect(host="127.0.0.1",user="root",password=os.environ["DB_PASSWORD"]) as con, con.cursor() as c:
                schema = "travel_018_test_"+uuid4().hex
                c.execute("CREATE DATABASE "+schema)
                con.select_db(schema)
                if ddl:
                    c.execute("CREATE TABLE "+ddl)
                probe(con, not ddl)


if __name__ == "__main__":
    if sys.argv[1:] == ["--child"]:
        try:
            child()
        except Exception as exc:
            print(type(exc).__name__,file=sys.stderr)
            sys.exit(3 if isinstance(exc,AssertionError) else 2)
    else:
        smoke()
