"""Run Stage 3 mutation bodies in fresh interpreters with one disposable server."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import pymysql
import run_regression as runner
import check_coverage_faults as inputs
import check_qa_mutations as products

BIN=Path("C:/Program Files/MySQL/MySQL Server 9.7/bin")


def one(group,index):
    port,server,password=json.load(sys.stdin)
    if port == 3306:
        raise RuntimeError("Unexpected server port")
    os.environ.update(DB_HOST="127.0.0.1",DB_NAME="travel_suite_placeholder",DB_PASSWORD=password,
                      DB_USER="root",PYTHON_DOTENV_DISABLED="1")
    real=pymysql.connect

    def connect(**kw):
        if (kw.get("host")!="127.0.0.1" or kw.get("port",port)!=port or kw.get("unix_socket")
            or kw.get("read_default_file")):
            raise RuntimeError("Unexpected destination")
        return real(**{**kw,"port":port})

    connect.disposable_port=port

    @contextmanager
    def attached(*args):
        pymysql.connect=connect
        with connect(host="127.0.0.1",user="root",password=password) as con, con.cursor() as c:
            c.execute("SELECT @@server_uuid")
            if c.fetchone() != (server,):
                raise RuntimeError("Unexpected server identity")
        yield
    runner.private_mysql=attached
    if group=="product":
        products.run_case(index)
    else:
        inputs.child(inputs.FAULTS[index])


def batch():
    inputs.manifest_checks()
    failures=[]
    with tempfile.TemporaryDirectory() as folder, runner.private_mysql(Path(folder),BIN):
        with pymysql.connect(host="127.0.0.1",user="root",password=os.environ["DB_PASSWORD"]) as con, con.cursor() as c:
            c.execute("SELECT @@server_uuid")
            payload=json.dumps([pymysql.connect.disposable_port,c.fetchone()[0],os.environ["DB_PASSWORD"]])
        for group,cases in [("product",products.CASES),("observation",inputs.FAULTS)]:
            for i,case in enumerate(cases):
                label,needle=case[0],case[-1]
                if len(sys.argv)>1 and label not in sys.argv[1:]:
                    continue
                result=subprocess.run([sys.executable,"-B","-u","-X","utf8",str(Path(__file__).resolve()),"--child",group,str(i)],
                    capture_output=True,text=True,encoding="utf8",input=payload,timeout=55)
                log=result.stdout+result.stderr
                found=[line for line in log.splitlines() if needle in line]
                if group=="product" and "Ran 1 test" not in log:
                    found=[]
                if label.startswith("R10-") and "scenario='distinct_destinations'" not in log:
                    found=[]
                if result.returncode and found and "COMPLETE current" not in log:
                    print("DETECTED",group,label,found[-1][:130],flush=True)
                else:
                    print("NOT DETECTED",group,label,log[-550:],flush=True)
                    failures.append(label)
    if failures:
        raise AssertionError(failures)
    print("COMPLETE mutations")


if __name__=="__main__":
    if sys.argv[1:2]==["--child"]:
        one(sys.argv[2],int(sys.argv[3]))
    else:
        batch()
