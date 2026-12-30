"""018 structural compatibility check. Business data is audited offline."""
import os
from threading import Lock

import pymysql
from config import DB_HOST, DB_USER, DB_PASSWORD, DB_NAME
from scripts.migrate_018_expand import COLUMNS, INDEXES, _column, _index, _fk


class DatabaseCompatibilityError(RuntimeError):
    """Safe reason code for the HTTP boundary."""


_TABLES = {
    "migration_018_state", "country_list", "location_list", "trip_list",
    "trip_country_list", "trip_location_list", "trip_country_review", "trip_location_review",
}
_VIEWS = {
    "trip_country_purpose_view": "trip_country_id,trip_id,country_id,purpose",
    "trip_location_purpose_view": "trip_location_id,trip_id,country_id,location_id,purpose",
    "country_visit_purpose_union_view": "trip_id,country_id,purpose",
    "country_region_view": "country_id,country_name,country_name_ko,visit_status,visit_count,region_id,region_name,region_name_ko",
}
for _kind in ("country", "location"):
    _VIEWS[_kind+"_visit_summary_view"] = _kind+"_id,pick_yn,actual_visit_count,representative_status"
    _VIEWS[_kind+"_visit_count_view"] = _kind+"_id,unlimited_visit_yn,actual_visit_count,visit_count,representative_status"

_verified = set()
_lock = Lock()


def invalidate_on_error(error):
    global _verified
    if isinstance(error, pymysql.MySQLError) and error.args and error.args[0] in (
        1054, 1146, 1356, 2003, 2006, 2013
    ):
        # In-flight probes can only publish to their own generation.
        _verified = set()


def _require(ok):
    if not ok:
        raise DatabaseCompatibilityError("incomplete")


def _review(cur, kind):
    table = f"trip_{kind}_review"
    _require(_index(cur, table, "PRIMARY", ("life_visit_id", "ordinary_visit_id")))
    cur.execute("""SELECT COLUMN_TYPE,IS_NULLABLE,COLUMN_DEFAULT FROM information_schema.COLUMNS
                   WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND COLUMN_NAME='state'""", (table,))
    _require(cur.fetchone() == ("enum('confirmed_duplicate','confirmed_independent','unreviewed')", "NO", "unreviewed"))
    cur.execute(f"SELECT updated_at FROM {table} LIMIT 0")
    for role in ("life", "ordinary"):
        name = f"fk_018_{kind}_{role}_review"
        cur.execute("""SELECT k.COLUMN_NAME,k.REFERENCED_TABLE_NAME,k.REFERENCED_COLUMN_NAME,
                              r.UPDATE_RULE,r.DELETE_RULE
                       FROM information_schema.KEY_COLUMN_USAGE k
                       JOIN information_schema.REFERENTIAL_CONSTRAINTS r
                         ON r.CONSTRAINT_SCHEMA=k.TABLE_SCHEMA AND r.TABLE_NAME=k.TABLE_NAME
                        AND r.CONSTRAINT_NAME=k.CONSTRAINT_NAME
                       WHERE k.TABLE_SCHEMA=DATABASE() AND k.REFERENCED_TABLE_SCHEMA=DATABASE()
                         AND k.TABLE_NAME=%s AND k.CONSTRAINT_NAME=%s ORDER BY k.ORDINAL_POSITION""",
                    (table, name))
        rows = cur.fetchall()
        fields = [(role+"_visit_id",f"trip_{kind}_id"), (role+"_trip_id","trip_id"), ("country_id","country_id")]
        if kind == "location":
            fields.append(("location_id","location_id"))
        _require([row[:3] for row in rows] == [(a,f"trip_{kind}_list",b) for a,b in fields])
        _require(all(row[3] in ("RESTRICT","NO ACTION") and row[4]=="CASCADE" for row in rows))


def _check_schema(cur):
    cur.execute("SELECT TABLE_NAME,TABLE_TYPE FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE()")
    objects = dict(cur.fetchall())
    if "migration_018_state" not in objects:
        cur.execute("""SELECT 1 FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()
                       AND TABLE_NAME='trip_list' AND COLUMN_NAME='trip_type'""")
        raise DatabaseCompatibilityError("incomplete" if cur.fetchone() or "trip_country_review" in objects else "unconverted")
    _require(all(objects.get(name) == "BASE TABLE" for name in _TABLES))
    _require(all(objects.get(name) == "VIEW" for name in _VIEWS))
    _require(_index(cur, "migration_018_state", "PRIMARY", ("stage",)))
    cur.execute("""SELECT COLUMN_NAME,COLUMN_TYPE,IS_NULLABLE FROM information_schema.COLUMNS
                   WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='migration_018_state'""")
    _require({("stage","varchar(32)","NO"), ("completed_at","datetime","NO")} <= set(cur.fetchall()))
    cur.execute("SELECT 1 FROM migration_018_state WHERE stage='data'")
    _require(cur.fetchone())
    for column in COLUMNS:
        _require(_column(cur, column))
    for definition in INDEXES:
        _require(_index(cur, *definition))
    _require(_index(cur, "trip_location_list", "uq_018_location_review_parent",
                    ("trip_location_id","trip_id","country_id","location_id")))
    _require(_fk(cur))
    for kind in ("country", "location"):
        cur.execute("""SELECT COLUMN_TYPE FROM information_schema.COLUMNS
                       WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND COLUMN_NAME='visit_status'""",
                    (kind+"_list",))
        _require(cur.fetchone() in (("enum('TRIP','STAY','WANT','WORK','LIFE','PICK')",),
                                    ("enum('TRIP','WORK','LIFE','PICK')",)))
        _review(cur, kind)
    for view, fields in _VIEWS.items():
        cur.execute(f"SELECT {fields} FROM {view} LIMIT 0")


def _verify(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT @@server_uuid, DATABASE(), CURRENT_USER(), @@port")
        uuid, schema, user, port = cur.fetchone()
        if not uuid or not user or not schema or port != conn.port:
            raise DatabaseCompatibilityError("target")
        if schema != DB_NAME:
            if not DB_NAME or schema.lower() != DB_NAME.lower():
                raise DatabaseCompatibilityError("target")
            cur.execute("SELECT @@lower_case_table_names")
            if cur.fetchone() not in ((1,), (2,)):
                raise DatabaseCompatibilityError("target")
        # Always key by the server's actual database, after checking the target.
        key = (os.getpid(), DB_HOST, port, uuid, schema, user, DB_USER, "018")
        if not _lock.acquire(timeout=10):
            raise DatabaseCompatibilityError("unavailable")
        try:
            cache = _verified
            if key not in cache:
                _check_schema(cur)
            # The caller may set transaction isolation before its first read.
            conn.rollback()
            cache.add(key)
        finally:
            _lock.release()


def get_connection():
    try:
        conn = pymysql.connect(host=DB_HOST, user=DB_USER, password=DB_PASSWORD, database=DB_NAME,
                               connect_timeout=10, read_timeout=10, write_timeout=10)
    except pymysql.MySQLError as exc:
        invalidate_on_error(exc)
        raise
    try:
        _verify(conn)
        # Restore PyMySQL's normal unbounded IO after the bounded probe.
        conn._read_timeout = conn._write_timeout = None
        return conn
    except BaseException as exc:
        invalidate_on_error(exc)
        try:
            conn.rollback()
        except pymysql.MySQLError:
            pass
        finally:
            if conn.open:
                conn.close()
        if isinstance(exc, DatabaseCompatibilityError):
            raise
        if isinstance(exc, pymysql.MySQLError):
            if exc.args[0] in (2006,2013):
                raise
            reason = "incomplete" if exc.args[0] in (1054,1146,1356) else "unavailable"
            raise DatabaseCompatibilityError(reason) from exc
        if isinstance(exc, RuntimeError):
            raise DatabaseCompatibilityError("incomplete") from exc
        raise
