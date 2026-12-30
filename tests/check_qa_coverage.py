"""Isolated R5 and R7 diagnostics. Reuse one synthetic schema, never retry a failure."""
from pathlib import Path
import os
import sys
import tempfile
import time
from unittest.mock import patch

import run_regression as runner

MYSQL = Path("C:/Program Files/MySQL/MySQL Server 9.7/bin")


def compare_cache(case):
    """One held INSERT, one waiter. Change sampling interval without issuing a new request."""
    from coverage_locks import query
    from coverage_races import country
    def sample(db,a,b,*args,**kwargs):
        start = time.monotonic()
        while True:
            edge = query(db, """SELECT w.BLOCKING_ENGINE_TRANSACTION_ID,w.REQUESTING_ENGINE_TRANSACTION_ID,
                w.BLOCKING_THREAD_ID,w.REQUESTING_THREAD_ID FROM performance_schema.data_lock_waits w""")
            cached = query(db,"""SELECT trx_id,trx_mysql_thread_id FROM information_schema.innodb_trx
                               WHERE trx_mysql_thread_id IN (%s,%s)""",(a,b))
            elapsed = time.monotonic()-start
            print(f"t={elapsed:.3f} owners={a}/{b} wait={edge} trx={cached}")
            if elapsed>=.75:
                break
            time.sleep(.04)
        time.sleep(.15)
        fresh = query(db,"""SELECT w.BLOCKING_ENGINE_TRANSACTION_ID,w.REQUESTING_ENGINE_TRANSACTION_ID,
                         x.trx_mysql_thread_id,y.trx_mysql_thread_id FROM performance_schema.data_lock_waits w
                         JOIN information_schema.innodb_trx x ON x.trx_id=w.BLOCKING_ENGINE_TRANSACTION_ID
                         JOIN information_schema.innodb_trx y ON y.trx_id=w.REQUESTING_ENGINE_TRANSACTION_ID""")
        print("after 150ms",fresh)
        case.assertTrue(any(row[2:]==(a,b) for row in fresh))
    def delayed():
        time.sleep(.3)
        return country("Probe")()
    with patch("coverage_locks.observe",sample):
        case.duplicate(country("Probe"),delayed,nation=True)


def exercise():
    from coverage_locks import Pair, preflight
    from coverage_races import country
    from test_visit_mysql import VisitMySQLTest

    preflight()
    case = VisitMySQLTest("test_country_name_race")
    try:
        case.setUp()
        if "--cache" in sys.argv:
            compare_cache(case)
            return
        start = Pair.start
        for delay in (0, .3):
            def launch(pair, request):
                def delayed():
                    time.sleep(delay)
                    return request()
                start(pair, delayed if delay and pair.jobs else request)
            with patch.object(Pair, "start", launch):
                for i in range(30):
                    name = f"Alpha-{int(delay*1000)}-{i}"
                    case.duplicate(country(name), country(name), nation=True)
                    case.assertIn(("error",1062),case.last_trace[1])
                    case.assertIn(("rollback",None),case.last_trace[1])
                    case.assertEqual(case.sql("SELECT country_name_ko FROM country_list WHERE country_name=%s",(name,)),[(None,)])
                    print(f"G01 OK delay={delay} iteration={i+1} HTTP=302/200 error=1062 rows=1",flush=True)
        case.sql("DELETE FROM country_list WHERE country_id<>1")
        case.second_country()
        for populated in (False, True):
            for i in range(3):
                case.concurrent_inserts(populated, i)
    finally:
        case.doCleanups()


if __name__ == "__main__":
    print(sys.version,flush=True)
    sys.path.insert(1,str(runner.ROOT))
    os.environ.update(TRAVEL_TEST_MYSQL="1", TRAVEL_018_ENABLED="1", TRAVEL_018_REVIEW_ONLY="0")
    with tempfile.TemporaryDirectory() as tmp, runner.private_mysql(Path(tmp),MYSQL):
        exercise()
    print("QA R5/R7 COMPLETE")
