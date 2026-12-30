"""Observe real blockers on a disposable server. No simulated DB responses."""
from contextlib import ExitStack
from concurrent.futures import Future
import threading
import time

import pymysql

NAME = "TravelProject.country_add"
OWNER = "SELECT IS_USED_LOCK('TravelProject.country_add')"


def query(db, sql, args=None):
    with db.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


def until(probe, label, timeout=4, interval=.04):
    end = time.monotonic() + timeout
    while not probe():
        if time.monotonic() >= end:
            raise TimeoutError(label)
        time.sleep(interval)


def observe(db, a, b, named=False, timeout=4, table=None):
    def visible():
        if named:
            rows = query(db, """SELECT t.PROCESSLIST_ID,l.LOCK_STATUS FROM performance_schema.metadata_locks l
                JOIN performance_schema.threads t ON t.THREAD_ID=l.OWNER_THREAD_ID
                WHERE l.OBJECT_TYPE='USER LEVEL LOCK' AND l.OBJECT_NAME=%s""", (NAME,))
            return (query(db, OWNER)[0][0] == a and (a,"GRANTED") in rows and (b,"PENDING") in rows)
        if table:
            return (a,b,table) in query(db, """SELECT a.PROCESSLIST_ID,b.PROCESSLIST_ID,l.OBJECT_NAME
                FROM performance_schema.data_lock_waits w
                JOIN performance_schema.data_locks l ON l.ENGINE=w.ENGINE
                    AND l.ENGINE_LOCK_ID=w.REQUESTING_ENGINE_LOCK_ID
                JOIN performance_schema.threads a ON a.THREAD_ID=w.BLOCKING_THREAD_ID
                JOIN performance_schema.threads b ON b.THREAD_ID=w.REQUESTING_THREAD_ID""")
        if (a,b) in query(db, """SELECT a.PROCESSLIST_ID,b.PROCESSLIST_ID
            FROM performance_schema.data_lock_waits w
            JOIN performance_schema.threads a ON a.THREAD_ID=w.BLOCKING_THREAD_ID
            JOIN performance_schema.threads b ON b.THREAD_ID=w.REQUESTING_THREAD_ID"""):
            return True
        # An implicit unique-index lock can be materialized by the waiter.
        # Resolve both transaction owners instead of trusting the creator ID.
        return (a,b) in query(db, """SELECT x.trx_mysql_thread_id,y.trx_mysql_thread_id
            FROM performance_schema.data_lock_waits w
            JOIN information_schema.innodb_trx x ON x.trx_id=w.BLOCKING_ENGINE_TRANSACTION_ID
            JOIN information_schema.innodb_trx y ON y.trx_id=w.REQUESTING_ENGINE_TRANSACTION_ID""")
    label = f"{'name' if named else 'row'} blocker={a} waiter={b}"
    if table:
        label += f" target={table}"
    # Rapid reads of INNODB_TRX can keep returning the pre-wait snapshot.
    # Only the transaction-owner fallback needs this cadence.
    until(visible, label, timeout, .15 if not (named or table) else .04)
    print("OBSERVED", label, flush=True)


def background(fn):
    future = Future()

    def run():
        try:
            future.set_result(fn())
        except BaseException as err:
            future.set_exception(err)

    threading.Thread(target=run, daemon=True).start()
    return future


def control():
    import os
    if not getattr(pymysql.connect, "disposable_port", None):
        raise RuntimeError("Lock checks require private_mysql")
    return pymysql.connect(host="127.0.0.1", user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
                           autocommit=True, connect_timeout=2, read_timeout=2, write_timeout=2)


def preflight():
    with ExitStack() as stack:
        def opened():
            db = control()
            stack.callback(lambda: db.close() if db.open else None)
            return db
        a, b, c = opened(), opened(), opened()
        ids = [x.thread_id() for x in (a,b,c)]
        if (len(set(ids)) != 3 or query(c, "SELECT VERSION(),@@performance_schema")[0] != ("9.7.0",1)
                or query(c, """SELECT ENABLED FROM performance_schema.setup_instruments
                         WHERE NAME='wait/lock/metadata/sql/mdl'""") != (("YES",),)):
            raise RuntimeError("Required MySQL lock instrumentation unavailable")
        key = query(c, "SELECT help_topic_id FROM mysql.help_topic ORDER BY help_topic_id LIMIT 1")[0][0]
        for named, statement in [(False, f"SELECT help_topic_id FROM mysql.help_topic WHERE help_topic_id={int(key)} FOR UPDATE"),
                                 (True, "SELECT GET_LOCK('TravelProject.country_add',8)")]:
            for db in (a,b):
                db.begin()
            expected = ((1 if named else key,),)
            if query(a, statement) != expected:
                raise RuntimeError("Cannot acquire probe lock")
            pending = background(lambda: query(b, statement))
            try:
                observe(c, *ids[:2], named)
            finally:
                a.rollback()
                if named:
                    if query(c, OWNER)[0][0] != ids[0]:
                        raise RuntimeError("Lost session lock")
                    a.close()
            if pending.result(5) != expected:
                raise RuntimeError("No lock handoff")
            b.rollback()
            if named:
                if query(c, OWNER)[0][0] != ids[1]:
                    raise RuntimeError("Unexpected lock owner")
                b.close()
                until(lambda: query(c, OWNER)[0][0] is None, "name lock leaked")
            elif query(c,"SELECT * FROM performance_schema.data_lock_waits"):
                raise RuntimeError("row wait leaked")
    print("PREFLIGHT 9.7.0 row/name handoff and release OK", flush=True)


class Pair:
    """Pause the first transaction at commit, or at an explicit SQL boundary."""
    def __init__(self, case, mode, inspect=None):
        self.case, self.mode, self.inspect = case, mode, inspect
        self.trace = [[], []]
        self.ready, self.release, self.cancel = threading.Event(), threading.Event(), threading.Event()
        self.after, self.resume = threading.Event(), threading.Event()
        self.jobs = []
        self.connections = []

    def pause(self, signal, release):
        signal.set()
        if not release.wait(8) or self.cancel.is_set():
            raise TimeoutError("cancelled at SQL boundary")

    def watch(self, db, index):
        trace = self.trace[index]
        cursor, commit, rollback = db.cursor, db.commit, db.rollback

        def write():
            if index == 0 and self.mode not in ("parallel", "rollback", "free", "insert"):
                self.pause(self.ready, self.release)
            if self.cancel.is_set():
                raise RuntimeError("cancelled before commit")
            commit()
            trace.append(("commit", None))

        def undo():
            if index == 0 and self.mode == "rollback" and not self.ready.is_set():
                self.pause(self.ready, self.release)
            rollback()
            trace.append(("rollback", None))

        def wrapped(*args, **kwargs):
            cur = cursor(*args, **kwargs)
            execute = cur.execute

            def run(statement, params=None):
                sql = " ".join(statement.split())
                if self.cancel.is_set():
                    raise RuntimeError("cancelled before SQL")
                if self.mode == "insert" and sql.startswith("INSERT INTO location_list"):
                    self.pause(self.ready if index == 0 else self.after, self.release)
                try:
                    n = execute(statement, params)
                except pymysql.MySQLError as err:
                    trace.append(("error", err.args[0]))
                    raise
                trace.append((sql, params))
                if self.mode == "free" and index == 0 and "GET_LOCK" in sql:
                    self.pause(self.ready, self.release)
                if self.mode == "parallel" and "FROM country_list" in sql and sql.endswith("FOR UPDATE"):
                    if index == 0:
                        self.pause(self.ready, self.release)
                    else:
                        self.pause(self.after, self.resume)
                elif (index == 1 and self.inspect and sql.endswith("FOR UPDATE") and not self.after.is_set()
                      and (self.mode=="rollback" or "FROM trip_list" not in sql)):
                    self.pause(self.after, self.resume)
                return n
            cur.execute = run
            return cur

        db.cursor, db.commit, db.rollback = wrapped, write, undo

    def start(self, request):
        index = len(self.jobs)
        db = self.case.connect(self.case.schema, write_timeout=5)
        self.connections.append(db)
        self.watch(db, index)

        def worker():
            try:
                self.case.request_context.observer = db
                return request()
            finally:
                if db.open:
                    try:
                        db.rollback()
                    finally:
                        db.close()
        self.jobs.append(background(worker))

    def wait(self, signal, limit=5):
        def done():
            for job in self.jobs:
                if job.done():
                    job.result()
            return signal.is_set()
        until(done, "missing synchronization signal", limit)

    def run(self, first, second):
        with control() as c:
            try:
                self.start(first)
                self.wait(self.ready)
                self.start(second)
                ids = [db.thread_id() for db in self.connections]
                self.case.assertEqual(len(set(ids+[c.thread_id()])),3)
                if self.mode == "insert":
                    self.wait(self.after)
                    locks = query(c, """SELECT t.PROCESSLIST_ID,l.INDEX_NAME,l.LOCK_MODE,l.LOCK_DATA
                        FROM performance_schema.data_locks l JOIN performance_schema.threads t
                        ON t.THREAD_ID=l.THREAD_ID WHERE l.OBJECT_SCHEMA=%s AND l.OBJECT_NAME='location_list'
                        AND l.LOCK_TYPE='RECORD' AND l.LOCK_STATUS='GRANTED'""", (self.case.schema,))
                    self.case.assertEqual({row[0] for row in locks},set(ids))
                    print("INSERT gate both ready",locks,flush=True)
                elif self.mode == "parallel":
                    self.wait(self.after)
                    # Both country locks held. Finish one insert before the other gap scan.
                    self.resume.set()
                    self.jobs[1].result(5)
                elif self.mode == "free":
                    self.case.assertEqual(query(c,OWNER)[0][0],ids[0])
                    self.jobs[1].result(4)
                    self.case.assertEqual(query(c,OWNER)[0][0],ids[0])
                else:
                    observe(c, *ids, self.mode=="name", timeout=2 if self.mode=="name" else 4,
                            table=self.mode if self.mode.endswith("_list") else None)
                self.release.set()
                if self.inspect:
                    self.wait(self.after)
                    self.inspect()
                    self.resume.set()
                return [job.result(8) for job in self.jobs]
            except BaseException:
                print("ABORT-WORKER pair failed", flush=True)
                raise
            finally:
                self.cancel.set()
                self.release.set()
                self.resume.set()
                end = time.monotonic()+5
                for job in self.jobs:
                    if not job.done():
                        try:
                            job.exception(max(0,end-time.monotonic()))
                        except TimeoutError:
                            break
                for db,job in zip(self.connections,self.jobs):
                    if not job.done() and db.open:
                        query(c, f"KILL CONNECTION {int(db.thread_id())}")
                until(lambda: all(j.done() for j in self.jobs), "workers remained", 2)
                for db in self.connections:
                    until(lambda: not query(c,"SELECT THREAD_ID FROM performance_schema.threads WHERE PROCESSLIST_ID=%s",
                                            (db.thread_id(),)), "connection remained", 2)
                until(lambda: query(c,OWNER)[0][0] is None, "name lock remained", 2)
