import logging

import pymysql

import db
from calendar_view import build_month
from repositories import explore as queries

logger = logging.getLogger(__name__)


def month(month, filters):
    connection = None
    error = None
    trips, countries, locations = [], [], []
    try:
        connection = db.get_connection()
        with connection.cursor(pymysql.cursors.DictCursor) as cursor:
            trips, countries, locations = queries.fetch_calendar_rows(cursor)
    except pymysql.MySQLError as db_error:
        db.invalidate_on_error(db_error)
        logger.exception("Calendar database read failed")
        error = "여행 기록을 불러오지 못했습니다. 데이터베이스 연결을 확인한 뒤 다시 시도해 주세요."
        trips, countries, locations = [], [], []
    finally:
        if connection is not None:
            connection.close()
    days, incomplete = build_month(trips, countries, locations, month, filters)
    return days, incomplete, error


def options(calendar_only, dashboard_scope):
    conn = None
    try:
        conn = db.get_connection()
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            options = queries.load_options(cursor, calendar_only, dashboard_scope)
        if calendar_only or dashboard_scope:
            # A city visit can have a recorded country different from its current master.
            pairs = {(v["trip_id"], v["id"]) for v in options["country_visits"]}
            pairs.update((v["trip_id"], v["country_id"]) for v in options["location_visits"])
            options["country_visits"] = [{"trip_id": t, "id": c} for t, c in sorted(pairs)]
        if calendar_only:
            for kind in ("country", "location"):
                visited = {v["id"] for v in options[kind + "_visits"]}
                options[kind] = [item for item in options[kind] if item["id"] in visited]
        return options
    except pymysql.MySQLError as db_error:
        db.invalidate_on_error(db_error)
        logger.exception("Travel options read failed")
        return None
    finally:
        if conn is not None:
            conn.close()


def search(query, kind, region, status, sort, direction, min_score, max_score, filters):
    conn = None

    try:
        conn = db.get_connection()
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            return queries.search_records(cursor, query, kind, region, status, sort, direction,
                                          min_score, max_score, filters)
    except pymysql.MySQLError as db_error:
        db.invalidate_on_error(db_error)
        logger.exception("Travel search database read failed")
        return None
    finally:
        if conn is not None:
            conn.close()
