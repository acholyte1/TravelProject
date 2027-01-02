import logging

import pymysql

import db
from dashboard_018 import build_dashboard
from repositories import stats as queries

logger = logging.getLogger(__name__)


def dashboard(filters):
    data = {key: [] for key in ("regions", "countries", "cities", "trips", "country_visits", "city_visits")}
    error = None
    conn = None
    try:
        conn = db.get_connection()
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            queries.start_snapshot(cursor)
            data = queries.load_dashboard(cursor)
    except pymysql.MySQLError as db_error:
        db.invalidate_on_error(db_error)
        logger.exception("Dashboard database read failed")
        error = "통계를 불러오지 못했습니다. 데이터베이스 연결을 확인한 뒤 다시 시도해 주세요."
    finally:
        if conn is not None:
            conn.close()
    stats = build_dashboard(data, filters)
    if error:
        years = [filters["year"]] if filters["year"] else []
    else:
        years = stats["year_options"]
        filters["year"] = stats["selected_year"]
    regions = list(data["regions"])
    if any(c["region_id"] is None for c in data["countries"]):
        regions.append({"id": "unclassified", "name": "미분류"})
    if filters["region_id"] is not None and not any(r["id"] == filters["region_id"] for r in regions):
        regions.append({"id": filters["region_id"], "name": ("대륙 정보 확인 불가" if error else "존재하지 않는 대륙")})
    return stats, years, regions, error
