import hashlib
import json
import os
import pymysql
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from flask import Flask, abort, jsonify, redirect, render_template, request, url_for
from db import get_connection, MigratedDatabaseError
from visit_details import digest, load_details, parse_details, save_urls
from trip_urls import load_trip_urls, parse_trip_urls, save_trip_urls

app = Flask(__name__)
# Disabled by default while the 018 expand/cutover is independently verified.
app.config["TRAVEL_018_ENABLED"] = os.getenv("TRAVEL_018_ENABLED") == "1"
app.config["TRAVEL_018_REVIEW_ONLY"] = os.getenv("TRAVEL_018_REVIEW_ONLY") == "1"


@app.before_request
def review_only_018():
    # Explicit offline maintenance on a prepared DB. Never use legacy routes
    # against converted data, and do not expose normal writes during review.
    if app.config["TRAVEL_018_REVIEW_ONLY"]:
        if request.endpoint in {"static","review_visits_018"}:
            return None
        return render_template("018_maintenance.html"),503



def typed_018():
    return app.config["TRAVEL_018_ENABLED"]


@app.context_processor
def purpose_context():
    if typed_018():
        from purpose_018 import PURPOSE_LABELS
        return dict(typed_018=True, visit_status_labels=PURPOSE_LABELS)
    return dict(typed_018=False)


@app.errorhandler(MigratedDatabaseError)
def migrated_database_error(error):
    return render_template("018_maintenance.html"),503


@app.before_request
def reject_new_special_dates():
    if not typed_018() or request.method != "POST":
        return None
    for key in ("in_date", "out_date", "location_in", "location_out", "visit_date"):
        if any(value.strip() == "9999-12-31" for value in request.form.getlist(key)):
            return jsonify(error="특수 날짜 9999-12-31은 입력할 수 없습니다."), 422
    if "urls" in request.form:
        try:
            urls=json.loads(request.form["urls"])
        except RecursionError:
            return jsonify(error="링크 목록 형식이 올바르지 않습니다."), 422
        except (ValueError, TypeError):
            return None  # The existing details validator rejects malformed JSON.
        if isinstance(urls,list) and any(isinstance(item,dict) and item.get("visit_date")=="9999-12-31" for item in urls):
            return jsonify(error="특수 날짜 9999-12-31은 입력할 수 없습니다."), 422
app.jinja_env.globals["visit_status_labels"] = {
    "TRIP": "여행",
    "STAY": "체류",
    "WANT": "방문 희망",
}


@app.template_filter("average_score")
def format_average_score(value):
    if not isinstance(value, (Decimal, int, float)):
        return "-"
    return str(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


PAGE_ERRORS = {
    400: ("잘못된 요청", "입력한 값이나 주소를 확인해 주세요."),
    404: ("페이지를 찾을 수 없습니다", "주소를 확인하거나 메뉴에서 페이지를 선택해 주세요."),
    405: ("허용되지 않는 요청", "메뉴에서 원하는 페이지로 이동해 주세요."),
    500: ("서버 오류", "요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요."),
}


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(405)
@app.errorhandler(500)
def page_error(error):
    response = error.get_response()
    if not request.path.startswith("/api/"):
        title, message = PAGE_ERRORS[error.code]
        response.set_data(render_template("error.html", title=title, message=message))
    return response


def master_018_values(form, *, country=False):
    from purpose_018 import map_code
    values=form.getlist("pick_yn")
    if values not in ([], ["Y"]):
        raise ValueError("방문 희망 값을 확인해 주세요.")
    if form.getlist("unlimited_visit_yn") or form.getlist("visit_status"):
        raise ValueError("018 방문 상태는 실제 방문 기록에서 자동 집계됩니다.")
    code=None
    if country:
        raw=form.getlist("map_code")
        if len(raw)>1: raise ValueError("지도 코드는 하나만 입력해 주세요.")
        code=map_code(raw[0] if raw else None)
    return ("Y" if values else "N"),code


def valid_visit_statuses():
    return {"TRIP","WORK","LIFE","PICK"} if typed_018() else {"TRIP","STAY","WANT"}


def parse_unlimited_visit(form):
    # 009 requires NULL for unlimited and a nonnegative legacy value otherwise.
    # Never accept a manual count or copy the live aggregate into the legacy column.
    flag = form.get("unlimited_visit_yn", "N")
    if flag not in ("Y", "N") or len(form.getlist("unlimited_visit_yn")) > 1:
        return flag, "무제한 방문 여부를 확인해 주세요."
    return flag, None


def validate_region_id(cursor, raw):
    if raw is None or raw == "":
        return None, None
    error = "등록된 지역을 선택해 주세요."
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 10:
        return raw, error
    region_id = int(raw)
    if not 1 <= region_id <= 2147483647:
        return raw, error
    cursor.execute(
        "SELECT region_id FROM region_list WHERE region_id = %s FOR SHARE",
        (region_id,),
    )
    if cursor.fetchone() is None:
        return raw, error
    return region_id, None


def parse_date(value):
    if not value:
        return None

    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def parse_optional_date(value):
    value = value.strip()
    if not value:
        return None, True

    parsed = parse_date(value)
    return parsed, parsed is not None


def outside_country_period(start, end, arrival, departure):
    from purpose_018 import safe_date
    start, end = safe_date(start), safe_date(end)
    return any((start is not None and day < start) or (end is not None and day > end)
               for day in (arrival, departure) if safe_date(day) is not None)


def visit_period_conflicts(start, end, existing_start, existing_end):
    # Missing dates are unknown, not open-ended intervals.
    if None in (start, end, existing_start, existing_end):
        return False
    if start == existing_start and end == existing_end:
        return True
    # A day visit at either endpoint is allowed; a day visit inside conflicts.
    return start < existing_end and existing_start < end


def has_visit_period_conflict(cursor, kind, trip_id, target_id, start, end, exclude_id=None):
    if start is None or end is None:
        return False
    table, target, pk, first, last = {
        "country": ("trip_country_list", "country_id", "trip_country_id", "in_date", "out_date"),
        "location": ("trip_location_list", "location_id", "trip_location_id", "location_in", "location_out"),
    }[kind]
    query = (
        f"SELECT {first} AS period_start, {last} AS period_end FROM {table} "
        f"WHERE trip_id = %s AND {target} = %s"
    )
    params = (trip_id, target_id)
    if exclude_id is not None:
        query += f" AND {pk} <> %s"
        params += (exclude_id,)
    # The caller locks the parent trip before any consistent read, so even under
    # REPEATABLE READ this snapshot includes the preceding writer's commit.
    cursor.execute(query, params)
    return any(
        visit_period_conflicts(start, end, row["period_start"], row["period_end"])
        for row in cursor.fetchall()
    )


def calculate_stayed_day(in_date, out_date):
    if in_date is None or out_date is None:
        return None

    return (out_date - in_date).days

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/travel")
def travel():
    return render_template("travel.html")


@app.get("/dashboard")
def dashboard_page():
    if typed_018():
        from dashboard_018 import build_dashboard, load_dashboard, STATUS_LABELS, YEAR_METRICS
    else:
        from dashboard import build_dashboard, load_dashboard, STATUS_LABELS, YEAR_METRICS

    def optional_number(name, minimum, maximum):
        raw = request.args.get(name, "")
        if not raw:
            return None
        if not raw.isascii() or not raw.isdecimal() or len(raw) > 10:
            raise ValueError
        value = int(raw)
        if not minimum <= value <= maximum:
            raise ValueError
        return value

    def flag(name, default):
        value = request.args.get(name, default)
        if value not in ("0", "1"):
            raise ValueError
        return value == "1"

    try:
        filters = detail_filter_ids()
        filters.update(year=optional_number("year", 1, 9999),
                       region_id=("unclassified" if request.args.get("region_id") == "unclassified"
                                  else optional_number("region_id", 0, 2147483647)),
                       status=request.args.get("status", ""),
                       sort=request.args.get("sort", "count"),
                       exclude_domestic=flag("exclude_domestic", "0"),
                       calendar_only=flag("calendar_only", "1"))
        if filters["status"] not in ("", *STATUS_LABELS) or filters["sort"] not in ("count", "score", "latest"):
            raise ValueError
    except ValueError:
        abort(400)
    data = {key: [] for key in ("regions", "countries", "cities", "trips", "country_visits", "city_visits")}
    error = None
    conn = None
    try:
        conn = get_connection()
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            # A consistent snapshot across all dashboard queries, without any writes.
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
            data = load_dashboard(cursor)
    except pymysql.MySQLError:
        app.logger.exception("Dashboard database read failed")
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
    template = "_dashboard_results.html" if request.headers.get("X-Dashboard-Results") == "1" else "dashboard.html"
    response = app.make_response((render_template(template, stats=stats, filters=filters,
                                                  years=years, regions=regions, statuses=STATUS_LABELS,
                                                  year_metrics=YEAR_METRICS, error=error), 503 if error else 200))
    response.vary.add("X-Dashboard-Results")
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/dashboard/reviews", methods=["GET", "POST"])
def review_visits_018():
    if not (typed_018() or app.config["TRAVEL_018_REVIEW_ONLY"]):
        abort(404)
    from review_018 import load_reviews, save_review
    conn=get_connection()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            if request.method=="POST":
                begin_018_write(cursor)
                try:
                    kind=request.form.get("kind")
                    a=request.form.get("life_visit_id",type=int)
                    b=request.form.get("ordinary_visit_id",type=int)
                    if kind not in ("country","location") or not a or not b or a<=0 or b<=0:
                        raise ValueError("방문 기록 ID를 입력해 주세요.")
                    cursor.execute(f"SELECT {kind}_id AS target FROM trip_{kind}_list WHERE trip_{kind}_id=%s",(a,))
                    target=cursor.fetchone()
                    if not target:
                        raise ValueError("방문 기록을 찾을 수 없습니다.")
                    lock_018_destinations(cursor,kind,[target["target"]])
                    _,rows,_=load_reviews(cursor)
                    if not any(v["visit_id"]==a and v["id"]==target["target"] for v in rows[kind]):
                        return jsonify(error="방문 대상이 변경되었습니다. 다시 확인해 주세요."),409
                    save_review(cursor,kind,a,b,request.form.get("state"),rows)
                except ValueError as exc:
                    conn.rollback()
                    return jsonify(error=str(exc)),422
                conn.commit()
                return redirect(url_for("review_visits_018"),code=303)
            _,_,candidates=load_reviews(cursor)
        return render_template("dashboard_reviews.html",candidates=candidates)
    finally:
        conn.close()


@app.after_request
def vary_calendar_results(response):
    if request.endpoint == "calendar_page":
        response.vary.add("X-Calendar-Results")
    return response


@app.route("/calendar")
def calendar_page():
    from calendar import monthrange
    from datetime import timedelta, timezone
    from calendar_view import build_month

    today = datetime.now(timezone(timedelta(hours=9))).date()
    month = request.args.get("month", type=int) if "month" in request.args else today.month
    if month is None or not 1 <= month <= 12:
        abort(400)
    selected_day = request.args.get("day", type=int) if "day" in request.args else (today.day if month == today.month else 1)
    if selected_day is None or not 1 <= selected_day <= monthrange(2000, month)[1]:
        abort(400)
    try:
        filters = detail_filter_ids()
    except ValueError:
        abort(400)
    params = {key: ",".join(map(str, ids)) for key, ids in filters.items() if ids}
    connection = None
    error = None
    trips, countries, locations = [], [], []
    try:
        connection = get_connection()
        with connection.cursor(pymysql.cursors.DictCursor) as cursor:
            cursor.execute(f"SELECT trip_id, trip_name, trip_memo, calendar_visible_yn, in_date, out_date{', trip_type' if typed_018() else ''} FROM trip_list WHERE is_deleted = 0 AND calendar_visible_yn = 'Y'")
            trips = cursor.fetchall()
            cursor.execute(f"""
                SELECT tc.trip_id, tc.country_id, tc.in_date, tc.out_date,
                       COALESCE(NULLIF(c.country_name_ko, ''), c.country_name) AS name{', p.purpose' if typed_018() else ''}
                FROM trip_country_list tc JOIN country_list c ON c.country_id = tc.country_id
                {"JOIN trip_country_purpose_view p USING(trip_country_id)" if typed_018() else ""}
                JOIN trip_list t ON t.trip_id = tc.trip_id WHERE t.is_deleted = 0 AND t.calendar_visible_yn = 'Y'
            """)
            countries = cursor.fetchall()
            cursor.execute(f"""
                SELECT tl.trip_id, tl.country_id, tl.location_id, tl.location_in, tl.location_out,
                       COALESCE(NULLIF(l.location_name_ko, ''), l.location_name) AS name{', p.purpose' if typed_018() else ''}
                FROM trip_location_list tl JOIN location_list l ON l.location_id = tl.location_id
                {"JOIN trip_location_purpose_view p USING(trip_location_id)" if typed_018() else ""}
                JOIN trip_list t ON t.trip_id = tl.trip_id WHERE t.is_deleted = 0 AND t.calendar_visible_yn = 'Y'
            """)
            locations = cursor.fetchall()
    except pymysql.MySQLError:
        app.logger.exception("Calendar database read failed")
        error = "여행 기록을 불러오지 못했습니다. 데이터베이스 연결을 확인한 뒤 다시 시도해 주세요."
        trips, countries, locations = [], [], []
    finally:
        if connection is not None:
            connection.close()
    days, incomplete = build_month(trips, countries, locations, month, filters)
    template = "_calendar_results.html" if request.headers.get("X-Calendar-Results") == "1" else "calendar.html"
    return render_template(template, month=month, selected_day=selected_day, params=params, filters=filters,
                           days=days, entries=days[selected_day], incomplete=incomplete,
                           today=today, error=error), (503 if error else 200)


@app.get("/api/travel/options")
def travel_options():
    calendar_only = request.args.get("scope") == "calendar"
    dashboard_scope = request.args.get("scope") == "dashboard"
    visibility = "AND t.calendar_visible_yn = 'Y'" if calendar_only else ""
    trip_name = ("CASE WHEN t.calendar_visible_yn = 'N' THEN CONCAT(trip_name, ' (만년달력 숨김)') "
                 "ELSE trip_name END" if dashboard_scope else "trip_name")
    conn = None
    try:
        conn = get_connection()
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            cursor.execute(f"""
                SELECT trip_id AS id, {trip_name} AS name, CAST(in_date AS CHAR) AS start_date
                FROM trip_list t WHERE t.is_deleted = 0 {visibility} ORDER BY in_date DESC, trip_id DESC
            """)
            options = {"trip": cursor.fetchall()}
            for kind in ("country", "location"):
                parent = ", country_id" if kind == "location" else ""
                cursor.execute(f"""
                    SELECT {kind}_id AS id, {kind}_name AS en,
                           COALESCE(NULLIF({kind}_name_ko, ''), {kind}_name) AS name
                           {parent}
                    FROM {kind}_list ORDER BY name, id
                """)
                options[kind] = cursor.fetchall()
                visit_parent = ", v.country_id" if (calendar_only or dashboard_scope) and kind == "location" else ""
                cursor.execute(f"""
                    SELECT DISTINCT v.trip_id, v.{kind}_id AS id{visit_parent}
                    FROM trip_{kind}_list v JOIN trip_list t ON t.trip_id = v.trip_id
                    WHERE t.is_deleted = 0 {visibility}
                """)
                options[kind + "_visits"] = cursor.fetchall()
        if calendar_only or dashboard_scope:
            # A city visit can have a recorded country different from its current master.
            pairs = {(v["trip_id"], v["id"]) for v in options["country_visits"]}
            pairs.update((v["trip_id"], v["country_id"]) for v in options["location_visits"])
            options["country_visits"] = [{"trip_id": t, "id": c} for t, c in sorted(pairs)]
        if calendar_only:
            for kind in ("country", "location"):
                visited = {v["id"] for v in options[kind + "_visits"]}
                options[kind] = [item for item in options[kind] if item["id"] in visited]
        return jsonify(options)
    except pymysql.MySQLError:
        app.logger.exception("Travel options read failed")
        return jsonify(error="상세 필터 목록을 불러오지 못했습니다."), 503
    finally:
        if conn is not None:
            conn.close()


def detail_filter_ids():
    return {key: travel_filter_ids(key) for key in ("trip_id", "country_id", "location_id")}


def travel_filter_ids(key):
    ids = []
    values = ",".join(request.args.getlist(key))
    for value in values.split(","):
        if not value:
            continue
        if not value.isascii() or not value.isdecimal() or len(value) > 19 or not int(value):
            raise ValueError
        ids.append(int(value))
    return list(dict.fromkeys(ids))


@app.route("/api/travel/search")
def travel_search():
    sort_columns = {
        "name": "name",
        "kind": "kind",
        "region": "region_name",
        "status": "visit_status",
        "visit_count": "visit_count",
        "avg_score": "avg_score",
    }
    kind_values = {
        "country": "country",
        "location": "location",
        "국가": "country",
        "도시": "location",
    }

    query = request.args.get("q", "").strip()
    kind = request.args.get("kind", "all").strip()
    region = request.args.get("region", "").strip()
    status = request.args.get("status", "").strip()
    sort = request.args.get("sort", "name").strip()
    direction = request.args.get("direction", "asc").strip()

    if sort not in sort_columns:
        sort = "name"
    if direction not in {"asc", "desc"}:
        direction = "asc"

    def score_bound(name):
        raw = request.args.get(name, "").strip()
        if not raw:
            return None
        try:
            value = Decimal(raw)
        except InvalidOperation:
            raise ValueError from None
        if not value.is_finite() or not 1 <= value <= 10:
            raise ValueError
        return value

    try:
        min_score = score_bound("min_score")
        max_score = score_bound("max_score")
    except ValueError:
        return jsonify({"error": "평점은 1~10 사이의 숫자로 입력해 주세요."}), 400
    if min_score is not None and max_score is not None and min_score > max_score:
        return jsonify({"error": "최소 평점은 최대 평점보다 높을 수 없습니다."}), 400

    where_clauses = []
    query_params = []

    if query:
        where_clauses.append(
            "(name LIKE %s OR location_name_en LIKE %s "
            "OR country_name LIKE %s OR country_name_en LIKE %s)"
        )
        query_params.extend([f"%{query}%"] * 4)
    if kind in kind_values:
        where_clauses.append("kind = %s")
        query_params.append(kind_values[kind])
    if region:
        where_clauses.append("region_name = %s")
        query_params.append(region)
    if status in valid_visit_statuses():
        where_clauses.append("visit_status = %s")
        query_params.append(status)

    if min_score is not None:
        where_clauses.append("avg_score >= %s")
        query_params.append(min_score)
    if max_score is not None:
        where_clauses.append("avg_score <= %s")
        query_params.append(max_score)

    try:
        filters = detail_filter_ids()
        trips = filters["trip_id"]
        countries = filters["country_id"]
        cities = filters["location_id"]
    except ValueError:
        return jsonify(error="상세 필터 ID가 올바르지 않습니다."), 400

    def placeholders(ids):
        return ", ".join(["%s"] * len(ids))

    if countries:
        where_clauses.append(f"country_id IN ({placeholders(countries)})")
        query_params.extend(countries)
    if cities:
        marks = placeholders(cities)
        where_clauses.append(f"""
            ((kind = 'location' AND id IN ({marks})) OR
             (kind = 'country' AND id IN (
                SELECT country_id FROM location_list WHERE location_id IN ({marks})
             )))
        """)
        query_params.extend(cities * 2)
    if trips:
        visits = []
        for destination in ("country", "location"):
            visits.append(f"""
                (kind = '{destination}' AND EXISTS (
                    SELECT 1 FROM trip_{destination}_list v
                    JOIN trip_list t ON t.trip_id = v.trip_id
                    WHERE v.{destination}_id = travel_records.id
                      AND t.is_deleted = 0 AND v.trip_id IN ({placeholders(trips)})
                ))
            """)
            query_params.extend(trips)
        where_clauses.append("(" + " OR ".join(visits) + ")")

    where_sql = ""
    if where_clauses:
        where_sql = "WHERE " + " AND ".join(where_clauses)

    # Unrated destinations always follow rated ones, regardless of direction.
    order_sql = f"{sort_columns[sort]} {direction.upper()}, kind ASC, id DESC"
    if sort == "avg_score":
        order_sql = "avg_score IS NULL ASC, " + order_sql

    conn = None

    try:
        conn = get_connection()
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            cursor.execute(
                f"""
                SELECT
                    id,
                    kind,
                    name,
                    country_name,
                    region_name,
                    visit_status,
                    visit_count,
                    unlimited_visit_yn,
                    avg_score,
                    score_count
                FROM (
                    SELECT
                        c.country_id AS id, c.country_id,
                        'country' AS kind,
                        COALESCE(NULLIF(c.country_name_ko, ''), c.country_name) AS name,
                        c.country_name AS location_name_en,
                        COALESCE(NULLIF(c.country_name_ko, ''), c.country_name) AS country_name,
                        c.country_name AS country_name_en,
                        r.region_name_ko AS region_name,
                        {"vc.representative_status" if typed_018() else "c.visit_status"} AS visit_status,
                        vc.visit_count AS visit_count,
                        vc.unlimited_visit_yn AS unlimited_visit_yn,
                        scores.avg_score AS avg_score,
                        COALESCE(scores.score_count, 0) AS score_count
                    FROM country_list c
                    JOIN country_visit_count_view vc USING (country_id)
                    LEFT JOIN country_score_view scores ON scores.country_id = c.country_id
                    LEFT JOIN region_list r
                        ON c.region_id = r.region_id

                    UNION ALL

                    SELECT
                        l.location_id AS id, l.country_id,
                        'location' AS kind,
                        COALESCE(NULLIF(l.location_name_ko, ''), l.location_name) AS name,
                        l.location_name AS location_name_en,
                        COALESCE(NULLIF(c.country_name_ko, ''), c.country_name) AS country_name,
                        c.country_name AS country_name_en,
                        COALESCE(lr.region_name_ko, cr.region_name_ko) AS region_name,
                        {"vc.representative_status" if typed_018() else "l.visit_status"} AS visit_status,
                        vc.visit_count AS visit_count,
                        vc.unlimited_visit_yn AS unlimited_visit_yn,
                        scores.avg_score AS avg_score,
                        COALESCE(scores.score_count, 0) AS score_count
                    FROM location_list l
                    JOIN location_visit_count_view vc USING (location_id)
                    LEFT JOIN location_score_view scores ON scores.location_id = l.location_id
                    INNER JOIN country_list c
                        ON l.country_id = c.country_id
                    LEFT JOIN region_list lr
                        ON l.region_id = lr.region_id
                    LEFT JOIN region_list cr
                        ON c.region_id = cr.region_id
                ) travel_records
                {where_sql}
                ORDER BY {order_sql}
                """,
                query_params,
            )
            items = cursor.fetchall()
    except pymysql.MySQLError:
        app.logger.exception("Travel search database read failed")
        return jsonify({"error": "여행 기록을 검색하지 못했습니다. 잠시 후 다시 시도해 주세요."}), 503
    finally:
        if conn is not None:
            conn.close()

    for item in items:
        item["avg_score_display"] = format_average_score(item.get("avg_score"))
    return jsonify({"items": items, "total": len(items)})

@app.route("/countries")
def countries():
    sort_columns = {
        "id": "country_id",
        "country": "COALESCE(NULLIF(country_name_ko, ''), country_name)",
        "status": "visit_status",
        "avg_score": "avg_score",
        "visit_count": "vc.visit_count",
        "region": "region_name",
    }
    sort = request.args.get("sort", "id")
    direction = request.args.get("direction", "desc")

    if sort not in sort_columns:
        sort = "id"
    if direction not in {"asc", "desc"}:
        direction = "desc"

    filters = {
        "country_id": request.args.get("country_id", "").strip(),
        "country_name": request.args.get("country_name", "").strip(),
        "visit_status": request.args.get("visit_status", "").strip(),
        "visit_count": request.args.get("visit_count", "").strip(),
        "region_id": request.args.get("region_id", "").strip(),
    }
    where_clauses = []
    query_params = []

    if filters["country_id"].isdigit():
        where_clauses.append("country_id = %s")
        query_params.append(int(filters["country_id"]))
    if filters["country_name"]:
        where_clauses.append("(country_name LIKE %s OR country_name_ko LIKE %s)")
        query_params.extend(
            [f"%{filters['country_name']}%", f"%{filters['country_name']}%"]
        )
    if filters["visit_status"] in valid_visit_statuses():
        where_clauses.append("visit_status = %s")
        query_params.append(filters["visit_status"])
    if filters["visit_count"].isdigit():
        where_clauses.append("vc.visit_count = %s")
        query_params.append(int(filters["visit_count"]))
    if filters["region_id"].isdigit():
        where_clauses.append("region_id = %s")
        query_params.append(int(filters["region_id"]))

    where_sql = ""
    if where_clauses:
        where_sql = "WHERE " + " AND ".join(where_clauses)

    conn = get_connection()

    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            cursor.execute(
                """
                SELECT region_id, region_name_ko
                FROM region_list
                ORDER BY region_name_ko
                """
            )
            regions = cursor.fetchall()

            cursor.execute(
                f"""
                SELECT
                    country_id,
                    COALESCE(NULLIF(country_name_ko, ''), country_name) AS country_name,
                    visit_status,
                    vc.visit_count,
                    vc.unlimited_visit_yn,
                    region_id,
                    region_name_ko AS region_name, avg_score
                FROM country_region_view
                JOIN country_visit_count_view vc USING (country_id)
                LEFT JOIN country_score_view USING (country_id)
                {where_sql}
                ORDER BY {"avg_score IS NULL," if sort == "avg_score" else ""} {sort_columns[sort]} {direction.upper()}, country_id DESC
                """,
                query_params,
            )
            countries = cursor.fetchall()
    finally:
        conn.close()

    return render_template(
        "countries/list.html",
        countries=countries,
        regions=regions,
        filters=filters,
        sort=sort,
        direction=direction,
    )

def country_name_exists(cursor, name, name_ko, exclude_id=None):
    exclusion = "AND country_id <> %s" if exclude_id is not None else ""
    params = (name, name_ko) if exclude_id is None else (name, name_ko, exclude_id)
    cursor.execute(
        f"""
        SELECT country_id
        FROM country_list
        WHERE (country_name = %s OR country_name_ko = %s)
        {exclusion}
        LIMIT 1
        """,
        params,
    )
    return cursor.fetchone() is not None


def lock_country_names(cursor):
    # The connection releases this lock when it closes.
    cursor.execute("SELECT GET_LOCK('TravelProject.country_add', 5) AS acquired")
    return cursor.fetchone()["acquired"] == 1


@app.get("/countries/add/check-name")
@app.get("/countries/<int:country_id>/edit/check-name")
def check_country_name(country_id=None):
    name = request.args.get("name", "").strip() or None
    name_ko = request.args.get("name_ko", "").strip() or None
    if not (name or name_ko):
        return jsonify(duplicate=False)

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            return jsonify(duplicate=country_name_exists(cursor, name, name_ko, country_id))
    finally:
        conn.close()


@app.route("/countries/add", methods=["GET", "POST"])
def add_country():
    modal = "add" if request.args.get("modal") == "add" else None
    conn = get_connection()
    error = None

    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            if request.method == "POST":
                country_name = request.form["country_name"].strip()
                country_name_ko = request.form.get("country_name_ko", "").strip() or None
                visit_status = request.form.get("visit_status", "")
                pick_yn, code = "N", None
                if typed_018():
                    try:
                        pick_yn, code = master_018_values(request.form, country=True)
                    except ValueError as exc:
                        error = error or str(exc)
                    unlimited_visit_yn = "N"
                else:
                    if visit_status not in {"TRIP", "STAY", "WANT"}:
                        error = error or "방문 상태를 선택해 주세요."
                    unlimited_visit_yn, count_error = parse_unlimited_visit(request.form)
                    error = error or count_error
                region_id = request.form.get("region_id") or None

                if error is None and country_name_ko and not lock_country_names(cursor):
                    error = "다른 국가를 등록 중입니다. 잠시 후 다시 시도해 주세요."

                if error is None and country_name_exists(cursor, country_name, country_name_ko):
                    error = "이미 등록된 국가입니다."

                if error is None:
                    region_id, error = validate_region_id(cursor, region_id)

                if error is None:
                    try:
                        if typed_018():
                            cursor.execute("INSERT INTO country_list(country_name,country_name_ko,region_id,pick_yn,map_code) VALUES(%s,%s,%s,%s,%s)",
                                           (country_name,country_name_ko,region_id,pick_yn,code))
                        else:
                            cursor.execute(
                                """
                                INSERT INTO country_list
                                    (country_name, country_name_ko, visit_status, visit_count, unlimited_visit_yn, region_id)
                                VALUES
                                    (%s, %s, %s, %s, %s, %s)
                                """,
                                (country_name, country_name_ko, visit_status, None if unlimited_visit_yn == "Y" else 0, unlimited_visit_yn, region_id),
                            )
                        if modal:
                            detail_url = url_for(
                                "edit_country", country_id=cursor.lastrowid, modal="detail"
                            )
                        conn.commit()
                        if modal:
                            return redirect(detail_url, code=303)
                        return redirect("/countries")
                    except pymysql.err.IntegrityError as exc:
                        conn.rollback()
                        if exc.args[0] != 1062:
                            raise
                        error = "이미 등록된 국가입니다."

            cursor.execute(
                """
                SELECT region_id, region_name_ko
                FROM region_list
                ORDER BY region_name_ko
                """
            )
            regions = cursor.fetchall()
    finally:
        conn.close()

    return render_template(
        "countries/_form.html" if modal else "countries/add.html",
        regions=regions,
        error=error,
        form_data=request.form,
        adding=True,
        modal=modal,
    )

@app.route("/countries/<int:country_id>/edit", methods=["GET", "POST"])
def edit_country(country_id):
    modal = request.args.get("modal")
    conn = get_connection()
    error = None
    country_locations = []
    country_trips = []
    country_tab = "cities"
    return_location = location_origin_country = None
    city_name = ""
    city_page = city_pages = 1
    country_name_ko = request.form.get("country_name_ko", "").strip() or None

    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            if request.method == "POST" and country_name_ko and not lock_country_names(cursor):
                error = "다른 국가를 저장 중입니다. 잠시 후 다시 시도해 주세요."

            cursor.execute(
                f"""
                SELECT
                    country_id,
                    country_name,
                    country_name_ko,
                    {"vc.representative_status AS visit_status" if typed_018() else "visit_status"},
                    vc.visit_count,
                    vc.unlimited_visit_yn,
                    region_id,
                    avg_score, score_count{', country_list.pick_yn, country_list.map_code' if typed_018() else ''}
                FROM country_list
                JOIN country_visit_count_view vc USING (country_id)
                LEFT JOIN country_score_view USING (country_id)
                WHERE country_id = %s
                """,
                (country_id,),
            )
            country = cursor.fetchone()

            if country is None:
                abort(404)

            if request.method == "POST":
                country_name = request.form["country_name"].strip()
                visit_status = request.form.get("visit_status", "")
                pick_yn, code = "N", None
                if typed_018():
                    try:
                        pick_yn, code = master_018_values(request.form, country=True)
                    except ValueError as exc:
                        error = error or str(exc)
                    unlimited_visit_yn = "N"
                else:
                    if visit_status not in {"TRIP", "STAY", "WANT"}:
                        error = error or "방문 상태를 선택해 주세요."
                    unlimited_visit_yn, count_error = parse_unlimited_visit(request.form)
                    error = error or count_error
                region_id = request.form.get("region_id") or None

                if error is None and country_name_exists(cursor, country_name, country_name_ko, country_id):
                    error = "이미 등록된 국가입니다."

                if error is None:
                    region_id, error = validate_region_id(cursor, region_id)

                if error is None:
                    try:
                        if typed_018():
                            cursor.execute("UPDATE country_list SET country_name=%s,country_name_ko=%s,region_id=%s,pick_yn=%s,map_code=%s WHERE country_id=%s",
                                           (country_name,country_name_ko,region_id,pick_yn,code,country_id))
                        else:
                            cursor.execute(
                                """
                                UPDATE country_list
                                SET
                                    country_name = %s,
                                    country_name_ko = %s,
                                    visit_status = %s,
                                    visit_count = IF(%s = 'Y', NULL, COALESCE(visit_count, 0)),
                                    unlimited_visit_yn = %s,
                                    region_id = %s
                                WHERE country_id = %s
                                """,
                                (
                                    country_name,
                                    country_name_ko,
                                    visit_status,
                                    unlimited_visit_yn,
                                    unlimited_visit_yn,
                                    region_id,
                                    country_id,
                                ),
                            )
                        conn.commit()
                        if modal == "edit":
                            return redirect(
                                url_for("edit_country", country_id=country_id, modal="detail"),
                                code=303,
                            )
                        return redirect("/countries")
                    except pymysql.err.IntegrityError as exc:
                        conn.rollback()
                        if exc.args[0] != 1062:
                            raise
                        error = "이미 등록된 국가입니다."

                form_data = {
                    "country_name": country_name,
                    "country_name_ko": country_name_ko or "",
                    "map_code": request.form.get("map_code", ""),
                    "visit_status": visit_status,
                    "unlimited_visit_yn": unlimited_visit_yn,
                    "pick_yn": pick_yn,
                    "region_id": region_id,
                }
            else:
                form_data = country

            if modal == "detail":
                return_location = request.args.get("return_location", type=int)
                location_origin_country = request.args.get("location_origin_country", type=int)
                if request.args.get("country_tab") == "trips":
                    country_tab = "trips"
                city_name = request.args.get("city_name", "").strip()
                city_page = max(1, request.args.get("city_page", 1, type=int))

            if modal == "detail" and not return_location and country_tab == "trips":
                cursor.execute(
                    """
                    SELECT t.trip_id, t.trip_name, t.in_date, t.out_date,
                           tc.in_date AS start_date, tc.out_date AS end_date, s.country_score AS score
                    FROM trip_list t
                    JOIN trip_country_list tc ON tc.trip_id = t.trip_id
                    LEFT JOIN trip_country_score s USING (trip_country_id)
                    WHERE t.is_deleted = 0 AND tc.country_id = %s
                    ORDER BY t.in_date DESC, t.trip_id DESC, tc.in_date, tc.trip_country_id
                    """,
                    (country_id,),
                )
                country_trips = group_scored_visits(cursor.fetchall())
            elif modal == "detail" and not return_location:
                params = (country_id,)
                name_filter = ""
                if city_name:
                    name_filter = "AND (LOCATE(%s, location_name) > 0 OR LOCATE(%s, location_name_ko) > 0)"
                    params += (city_name, city_name)
                cursor.execute(
                    f"SELECT COUNT(*) AS total FROM location_list WHERE country_id = %s {name_filter}",
                    params,
                )
                page_size = 5
                city_pages = max(1, (cursor.fetchone()["total"] + page_size - 1) // page_size)
                city_page = min(city_pages, city_page)
                cursor.execute(
                    f"""
                    SELECT location_id,
                           COALESCE(NULLIF(location_name_ko, ''), location_name) AS location_name,
                           {"vc.representative_status AS visit_status" if typed_018() else "visit_status"}, vc.visit_count, vc.unlimited_visit_yn
                    FROM location_list
                    JOIN location_visit_count_view vc USING (location_id)
                    WHERE country_id = %s {name_filter}
                    ORDER BY location_name, location_id
                    LIMIT %s OFFSET %s
                    """,
                    (*params, page_size, (city_page - 1) * page_size),
                )
                country_locations = cursor.fetchall()

            cursor.execute(
                """
                SELECT region_id, region_name_ko
                FROM region_list
                ORDER BY region_name_ko
                """
            )
            regions = cursor.fetchall()
    finally:
        conn.close()

    template = {
        "detail": "countries/_detail.html",
        "edit": "countries/_form.html",
    }.get(modal, "countries/edit.html")
    return render_template(
        template,
        country=country,
        country_locations=country_locations,
        country_trips=country_trips,
        country_tab=country_tab,
        return_location=return_location,
        location_origin_country=location_origin_country,
        city_name=city_name,
        city_page=city_page,
        city_pages=city_pages,
        regions=regions,
        error=error,
        form_data=form_data,
        modal=modal,
    )


@app.route("/locations")
def locations():
    sort_columns = {
        "id": "c.location_id",
        "country": "COALESCE(NULLIF(co.country_name_ko, ''), co.country_name)",
        "location": "COALESCE(NULLIF(c.location_name_ko, ''), c.location_name)",
        "status": "vc.representative_status" if typed_018() else "c.visit_status",
        "avg_score": "avg_score",
        "visit_count": "vc.visit_count",
        "region": "r.region_name_ko",
    }
    sort = request.args.get("sort", "id")
    direction = request.args.get("direction", "desc")

    if sort not in sort_columns:
        sort = "id"
    if direction not in {"asc", "desc"}:
        direction = "desc"

    filters = {
        "location_id": request.args.get("location_id", "").strip(),
        "country_id": request.args.get("country_id", "").strip(),
        "location_name": request.args.get("location_name", "").strip(),
        "visit_status": request.args.get("visit_status", "").strip(),
        "visit_count": request.args.get("visit_count", "").strip(),
        "region_id": request.args.get("region_id", "").strip(),
    }
    where_clauses = []
    query_params = []

    if filters["location_id"].isdigit():
        where_clauses.append("c.location_id = %s")
        query_params.append(int(filters["location_id"]))
    if filters["country_id"].isdigit():
        where_clauses.append("c.country_id = %s")
        query_params.append(int(filters["country_id"]))
    if filters["location_name"]:
        where_clauses.append(
            "(c.location_name LIKE %s OR c.location_name_ko LIKE %s)"
        )
        query_params.extend(
            [f"%{filters['location_name']}%", f"%{filters['location_name']}%"]
        )
    if filters["visit_status"] in valid_visit_statuses():
        where_clauses.append(("vc.representative_status" if typed_018() else "c.visit_status") + " = %s")
        query_params.append(filters["visit_status"])
    if filters["visit_count"].isdigit():
        where_clauses.append("vc.visit_count = %s")
        query_params.append(int(filters["visit_count"]))
    if filters["region_id"].isdigit():
        where_clauses.append("c.region_id = %s")
        query_params.append(int(filters["region_id"]))

    where_sql = ""
    if where_clauses:
        where_sql = "WHERE " + " AND ".join(where_clauses)

    conn = get_connection()

    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            cursor.execute(
                """
                SELECT country_id,
                       COALESCE(NULLIF(country_name_ko, ''), country_name) AS country_name
                FROM country_list
                ORDER BY COALESCE(NULLIF(country_name_ko, ''), country_name)
                """
            )
            countries = cursor.fetchall()

            cursor.execute(
                """
                SELECT region_id, region_name_ko
                FROM region_list
                ORDER BY region_name_ko
                """
            )
            regions = cursor.fetchall()

            cursor.execute(
                f"""
                SELECT
                    c.location_id,
                    c.country_id,
                    COALESCE(NULLIF(co.country_name_ko, ''), co.country_name) AS country_name,
                    COALESCE(NULLIF(c.location_name_ko, ''), c.location_name) AS location_name,
                    {"vc.representative_status AS visit_status" if typed_018() else "c.visit_status"},
                    vc.visit_count,
                    vc.unlimited_visit_yn,
                    c.region_id,
                    r.region_name_ko AS region_name, avg_score
                FROM location_list c
                JOIN location_visit_count_view vc USING (location_id)
                LEFT JOIN location_score_view scores ON scores.location_id = c.location_id
                INNER JOIN country_list co
                    ON c.country_id = co.country_id
                LEFT JOIN region_list r
                    ON c.region_id = r.region_id
                {where_sql}
                ORDER BY {"avg_score IS NULL," if sort == "avg_score" else ""} {sort_columns[sort]} {direction.upper()}, c.location_id DESC
                """,
                query_params,
            )
            locations = cursor.fetchall()
    finally:
        conn.close()

    return render_template(
        "locations/list.html",
        locations=locations,
        countries=countries,
        regions=regions,
        filters=filters,
        sort=sort,
        direction=direction,
    )


def location_name_exists(cursor, country_id, name, name_ko, exclude_id=None, *, lock=False):
    exclusion = "AND location_id <> %s" if exclude_id is not None else ""
    params = (country_id, name, name_ko)
    if exclude_id is not None:
        params += (exclude_id,)
    locking_clause = "FOR UPDATE" if lock else ""
    cursor.execute(
        f"""
        SELECT location_id
        FROM location_list
        WHERE country_id = %s
          AND (location_name = %s OR location_name_ko = %s)
        {exclusion}
        LIMIT 1
        {locking_clause}
        """,
        params,
    )
    return cursor.fetchone() is not None


@app.get("/locations/add/check-name")
@app.get("/locations/<int:location_id>/edit/check-name")
def check_location_name(location_id=None):
    country_id = request.args.get("country_id", type=int)
    name = request.args.get("name", "").strip() or None
    name_ko = request.args.get("name_ko", "").strip() or None
    if not country_id or country_id < 1 or not (name or name_ko):
        return jsonify(duplicate=False)

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            return jsonify(duplicate=location_name_exists(cursor, country_id, name, name_ko, location_id))
    finally:
        conn.close()


@app.route("/locations/add", methods=["GET", "POST"])
def add_location():
    modal = "add" if request.args.get("modal") == "add" else None
    conn = get_connection()
    error = None

    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            if request.method == "POST":
                country_id = request.form.get("country_id", "").strip()
                location_name = request.form.get("location_name", "").strip()
                location_name_ko = request.form.get("location_name_ko", "").strip() or None
                visit_status = request.form.get("visit_status", "")
                pick_yn = "N"
                if typed_018():
                    try:
                        pick_yn, _ = master_018_values(request.form)
                    except ValueError as exc:
                        error = error or str(exc)
                    unlimited_visit_yn = "N"
                else:
                    unlimited_visit_yn, count_error = parse_unlimited_visit(request.form)
                    error = error or count_error
                region_id = request.form.get("region_id") or None

                if (
                    not country_id.isdigit()
                    or not location_name
                    or (not typed_018() and visit_status not in {"TRIP", "STAY", "WANT"})
                ):
                    error = "국가, 도시명, 방문 상태를 입력해 주세요."
                elif error is None:
                    cursor.execute(
                        "SELECT country_id FROM country_list WHERE country_id = %s FOR UPDATE",
                        (int(country_id),),
                    )
                    if cursor.fetchone() is None:
                        error = "등록된 국가를 선택해 주세요."
                    elif location_name_exists(cursor, int(country_id), location_name, location_name_ko, lock=True):
                        error = "선택한 국가에 이미 등록된 도시입니다."

                    if error is None:
                        region_id, error = validate_region_id(cursor, region_id)

                    if error is None:
                        try:
                            if typed_018():
                                cursor.execute("INSERT INTO location_list(country_id,location_name,location_name_ko,region_id,pick_yn) VALUES(%s,%s,%s,%s,%s)",
                                               (int(country_id),location_name,location_name_ko,region_id,pick_yn))
                            else:
                                cursor.execute(
                                    """
                                    INSERT INTO location_list
                                        (country_id, location_name, location_name_ko,
                                         visit_status, visit_count, unlimited_visit_yn, region_id)
                                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                                    """,
                                    (
                                        int(country_id),
                                        location_name,
                                        location_name_ko,
                                        visit_status,
                                        None if unlimited_visit_yn == "Y" else 0,
                                        unlimited_visit_yn,
                                        region_id,
                                    ),
                                )
                            if modal:
                                detail_url = url_for(
                                    "edit_location", location_id=cursor.lastrowid, modal="detail"
                                )
                            conn.commit()
                            if modal:
                                return redirect(detail_url, code=303)
                            return redirect("/locations")
                        except pymysql.err.IntegrityError as exc:
                            conn.rollback()
                            if exc.args[0] != 1062:
                                raise
                            error = "선택한 국가에 이미 등록된 도시입니다."

            cursor.execute(
                """
                SELECT country_id,
                       COALESCE(NULLIF(country_name_ko, ''), country_name) AS country_name
                FROM country_list
                ORDER BY COALESCE(NULLIF(country_name_ko, ''), country_name)
                """
            )
            countries = cursor.fetchall()

            cursor.execute(
                """
                SELECT region_id, region_name_ko
                FROM region_list
                ORDER BY region_name_ko
                """
            )
            regions = cursor.fetchall()
    finally:
        conn.close()

    return render_template(
        "locations/_form.html" if modal else "locations/add.html",
        countries=countries,
        regions=regions,
        error=error,
        form_data=request.form,
        adding=True,
        modal=modal,
    )


@app.route("/locations/<int:location_id>/edit", methods=["GET", "POST"])
def edit_location(location_id):
    modal = request.args.get("modal")
    templates = {"detail": "locations/_detail.html", "edit": "locations/_form.html"}
    if modal not in templates:
        modal = None
    from_country = request.args.get("from_country", type=int) if modal else None
    country_list_state = {}
    if from_country:
        country_list_state = {
            "city_name": request.args.get("city_name") or None,
            "city_page": request.args.get("city_page", type=int),
        }
    conn = get_connection()
    error = None
    location_trips = []

    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            cursor.execute(
                f"""
                SELECT
                    location_id,
                    country_id,
                    location_name,
                    location_name_ko,
                    {"vc.representative_status AS visit_status" if typed_018() else "visit_status"},
                    vc.visit_count,
                    vc.unlimited_visit_yn,
                    region_id,
                    avg_score, score_count{', location_list.pick_yn' if typed_018() else ''}
                FROM location_list
                JOIN location_visit_count_view vc USING (location_id)
                LEFT JOIN location_score_view USING (location_id)
                WHERE location_id = %s
                """,
                (location_id,),
            )
            location = cursor.fetchone()

            if location is None:
                abort(404)

            if request.method == "POST":
                country_id = request.form.get("country_id", "").strip()
                location_name = request.form.get("location_name", "").strip()
                location_name_ko = request.form.get("location_name_ko", "").strip() or None
                visit_status = request.form.get("visit_status", "")
                pick_yn = "N"
                if typed_018():
                    try:
                        pick_yn, _ = master_018_values(request.form)
                    except ValueError as exc:
                        error = error or str(exc)
                    unlimited_visit_yn = "N"
                else:
                    unlimited_visit_yn, count_error = parse_unlimited_visit(request.form)
                    error = error or count_error
                region_id = request.form.get("region_id") or None

                if (
                    not country_id.isdigit()
                    or not location_name
                    or (not typed_018() and visit_status not in {"TRIP", "STAY", "WANT"})
                ):
                    error = "국가, 도시명, 방문 상태를 입력해 주세요."
                elif error is None:
                    cursor.execute(
                        "SELECT country_id FROM country_list WHERE country_id = %s FOR UPDATE",
                        (int(country_id),),
                    )
                    if cursor.fetchone() is None:
                        error = "등록된 국가를 선택해 주세요."
                    elif location_name_exists(
                        cursor, int(country_id), location_name, location_name_ko, location_id, lock=True
                    ):
                        error = "선택한 국가에 이미 등록된 도시입니다."

                    if error is None:
                        region_id, error = validate_region_id(cursor, region_id)

                    if error is None:
                        try:
                            if typed_018():
                                cursor.execute("UPDATE location_list SET country_id=%s,location_name=%s,location_name_ko=%s,region_id=%s,pick_yn=%s WHERE location_id=%s",
                                               (int(country_id),location_name,location_name_ko,region_id,pick_yn,location_id))
                            else:
                                cursor.execute(
                                    """
                                    UPDATE location_list
                                    SET
                                        country_id = %s,
                                        location_name = %s,
                                        location_name_ko = %s,
                                        visit_status = %s,
                                        visit_count = IF(%s = 'Y', NULL, COALESCE(visit_count, 0)),
                                        unlimited_visit_yn = %s,
                                        region_id = %s
                                    WHERE location_id = %s
                                    """,
                                    (
                                        int(country_id),
                                        location_name,
                                        location_name_ko,
                                        visit_status,
                                        unlimited_visit_yn,
                                        unlimited_visit_yn,
                                        region_id,
                                        location_id,
                                    ),
                                )
                            conn.commit()
                            if modal == "edit":
                                return redirect(
                                    url_for(
                                        "edit_location", location_id=location_id,
                                        modal="detail", from_country=from_country,
                                        **country_list_state,
                                    ),
                                    code=303,
                                )
                            return redirect("/locations")
                        except pymysql.err.IntegrityError as exc:
                            conn.rollback()
                            if exc.args[0] != 1062:
                                raise
                            error = "선택한 국가에 이미 등록된 도시입니다."

                form_data = {
                    "country_id": country_id,
                    "location_name": location_name,
                    "location_name_ko": location_name_ko or "",
                    "visit_status": visit_status,
                    "unlimited_visit_yn": unlimited_visit_yn,
                    "pick_yn": pick_yn,
                    "region_id": region_id,
                }
            else:
                form_data = location

            cursor.execute(
                """
                SELECT country_id,
                       COALESCE(NULLIF(country_name_ko, ''), country_name) AS country_name
                FROM country_list
                ORDER BY COALESCE(NULLIF(country_name_ko, ''), country_name)
                """
            )
            countries = cursor.fetchall()

            cursor.execute(
                """
                SELECT region_id, region_name_ko
                FROM region_list
                ORDER BY region_name_ko
                """
            )
            regions = cursor.fetchall()
            if modal == "detail":
                cursor.execute(
                    """
                    SELECT t.trip_id, t.trip_name, t.in_date, t.out_date,
                           tl.location_in AS start_date, tl.location_out AS end_date, s.location_score AS score
                    FROM trip_list t
                    JOIN trip_location_list tl ON tl.trip_id = t.trip_id
                    LEFT JOIN trip_location_score s USING (trip_location_id)
                    WHERE t.is_deleted = 0 AND tl.location_id = %s
                    ORDER BY t.in_date DESC, t.trip_id DESC, tl.location_in, tl.trip_location_id
                    """,
                    (location_id,),
                )
                location_trips = group_scored_visits(cursor.fetchall())
    finally:
        conn.close()

    return render_template(
        templates.get(modal, "locations/edit.html"),
        location=location,
        location_trips=location_trips,
        from_country=from_country,
        country_list_state=country_list_state,
        countries=countries,
        regions=regions,
        error=error,
        form_data=form_data,
        modal=modal,
    )


def group_scored_visits(rows):
    trips = {}
    for row in rows:
        trip = trips.setdefault(row["trip_id"], {**row, "visits": []})
        trip["visits"].append(row)
    return list(trips.values())


def trip_modal_context():
    country_id = request.args.get("from_country", type=int)
    location_id = request.args.get("from_location", type=int)
    if not (country_id or location_id):
        return {}
    return {
        "from_country": country_id,
        "from_location": location_id,
        "city_name": request.args.get("city_name") or None,
        "city_page": request.args.get("city_page", type=int),
        "location_origin_country": request.args.get("location_origin_country", type=int),
    }


VISIT_LOCK_RETRY_MESSAGE = "다른 저장 작업과 충돌했습니다. 잠시 후 다시 시도해 주세요."


def detail_submission():
    return request.method == "POST" and request.headers.get("X-Trip-Detail") == "1"


def load_timeline(cursor, trip_id):
    cursor.execute(
        f"""
        SELECT
            tc.trip_country_id,
            tc.country_id,
            COALESCE(NULLIF(c.country_name_ko, ''), c.country_name) AS country_name,
            tc.in_date,
            tc.out_date,
            tc.stayed_day,
            s.country_score AS score{", tc.visit_purpose" if typed_018() else ""}
        FROM trip_country_list tc
        LEFT JOIN trip_country_score s ON s.trip_country_id = tc.trip_country_id
        INNER JOIN country_list c
            ON tc.country_id = c.country_id
        WHERE tc.trip_id = %s
        ORDER BY tc.in_date IS NULL, tc.in_date, tc.trip_country_id
        """,
        (trip_id,),
    )
    trip_countries = cursor.fetchall()
    cursor.execute(
        f"""
        SELECT tl.trip_location_id, tl.country_id, tl.location_id,
               tl.location_in, tl.location_out, tl.stayed_day, tl.sort_order, tl.memo,
               (l.country_id <> tl.country_id) AS mismatch,
               COALESCE(NULLIF(mc.country_name_ko, ''), mc.country_name) AS master_country_name,
               COALESCE(NULLIF(l.location_name_ko, ''), l.location_name) AS location_name,
               COALESCE(NULLIF(c.country_name_ko, ''), c.country_name) AS country_name,
               s.location_score AS score{", tl.trip_country_id, tl.visit_purpose" if typed_018() else ""}
        FROM trip_location_list tl
        LEFT JOIN trip_location_score s ON s.trip_location_id = tl.trip_location_id
        JOIN location_list l ON l.location_id = tl.location_id
        JOIN country_list mc ON mc.country_id = l.country_id
        JOIN country_list c ON c.country_id = tl.country_id
        WHERE tl.trip_id = %s
        ORDER BY tl.location_in IS NULL, tl.location_in, tl.sort_order IS NULL, tl.sort_order, tl.trip_location_id
        """,
        (trip_id,),
    )
    cities = cursor.fetchall()
    return trip_countries, cities


def timeline_order(visits, cities, pending):
    # Scores can change independently without invalidating a reorder.
    snapshot = [
        [(v["trip_country_id"], v["country_id"], v["in_date"], v["out_date"]) for v in visits],
        [(c["trip_location_id"], c["country_id"], c["location_id"], c["location_in"],
          c["location_out"], c.get("sort_order"), c.get("mismatch"), c.get("trip_country_id")) for c in cities],
    ]
    version = hashlib.sha256(json.dumps(snapshot, default=str).encode()).hexdigest()
    active = {v["country_id"] for v in visits}
    paths = [v["cities"] for v in visits]
    paths.extend(rows for country, rows in pending.items() if country in active)
    groups = []
    for path in paths:
        days = {}
        for city in path:
            if city["location_in"] and not city.get("mismatch"):
                days.setdefault(city["location_in"], []).append(city)
        for rows in days.values():
            if len(rows) > 1:
                for city in rows:
                    city["order_group"] = len(groups)
                groups.append([city["trip_location_id"] for city in rows])
    return version, groups


@app.post("/trips/<int:trip_id>/city-order")
def save_city_order(trip_id):
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or set(body) != {"version", "groups"}:
        abort(400)
    groups = body["groups"]
    if (not isinstance(body["version"], str) or not isinstance(groups, list) or not groups
            or any(not isinstance(row, list) or any(type(key) is not int for key in row)
                   for row in groups)):
        abort(400)

    with get_connection() as conn, conn.cursor(pymysql.cursors.DictCursor) as cursor:
        try:
            # All visit writers lock the parent before their first snapshot read.
            cursor.execute("SELECT trip_id FROM trip_list WHERE trip_id = %s AND is_deleted = 0 FOR UPDATE",
                           (trip_id,))
            if cursor.fetchone() is None:
                abort(404)
            visits, cities = load_timeline(cursor, trip_id)
            pending = group_trip_cities(visits, cities)
            version, current = timeline_order(visits, cities, pending)
            if version != body["version"]:
                return jsonify(error="방문 기록이 변경되었습니다. 새로고침 후 다시 편집해 주세요."), 409
            if len(groups) != len(current) or any(
                sorted(new) != sorted(old) for new, old in zip(groups, current)
            ):
                abort(400)
            changes = [(rank, trip_id, key) for new, old in zip(groups, current) if new != old
                       for rank, key in enumerate(new, 1)]
            if changes:
                cursor.executemany(
                    "UPDATE trip_location_list SET sort_order=%s WHERE trip_id=%s AND trip_location_id=%s",
                    changes,
                )
            conn.commit()
        except pymysql.err.OperationalError as exc:
            conn.rollback()
            if exc.args[0] not in (1205, 1213):
                raise
            return jsonify(error=VISIT_LOCK_RETRY_MESSAGE), 409
    return jsonify(saved=True)


def group_trip_cities(visits, cities):
    # Use the recorded country even if the city master later changes.
    # A sole visit owns all dates. Repeated visits require exactly one
    # fully containing period. Pending cities block deletion for that country.
    by_country = {}
    pending = {}
    for visit in visits:
        visit["cities"] = []
        by_country.setdefault(visit["country_id"], []).append(visit)
    for city in cities:
        country_id = city["country_id"]
        candidates = by_country.get(country_id, [])
        if "trip_country_id" in city:
            candidates = [v for v in candidates if v["trip_country_id"] == city["trip_country_id"]]
        elif len(candidates) > 1:
            start, end = city["location_in"], city["location_out"]
            candidates = [
                v for v in candidates
                if start and end and v["in_date"] and v["out_date"]
                and v["in_date"] <= start <= end <= v["out_date"]
            ]
        if len(candidates) == 1:
            candidates[0]["cities"].append(city)
        else:
            pending.setdefault(country_id, []).append(city)
    return pending


def country_delete_block(cursor, trip_id, visit_id):
    cursor.execute(
        """
        SELECT trip_country_id, country_id, in_date, out_date
        FROM trip_country_list WHERE trip_id = %s FOR UPDATE
        """,
        (trip_id,),
    )
    visits = cursor.fetchall()
    target = next((v for v in visits if v["trip_country_id"] == visit_id), None)
    if target is None:
        return "삭제할 국가 방문 기록을 찾을 수 없습니다.", 404
    country_id = target["country_id"]
    cursor.execute(
        f"""
        SELECT country_id, location_id, location_in, location_out{", trip_country_id" if typed_018() else ""} FROM trip_location_list
        WHERE trip_id = %s AND country_id = %s FOR UPDATE
        """,
        (trip_id, country_id),
    )
    pending = group_trip_cities(visits, cursor.fetchall())
    blockers = target["cities"] or pending.get(country_id)
    if not blockers:
        return None
    cursor.execute(
        "SELECT COALESCE(NULLIF(location_name_ko, ''), location_name) AS name "
        "FROM location_list WHERE location_id = %s",
        (blockers[0]["location_id"],),
    )
    city = cursor.fetchone()
    name = city["name"] if city else "이름 미확인"
    if target["cities"]:
        return f"이 회차에 방문 도시({name})가 있어 삭제할 수 없습니다.", 409
    return f"방문 회차가 미확정인 도시({name})가 있습니다. 방문 일정을 먼저 확인해 주세요.", 409


@app.post("/trips/<int:trip_id>/visits/<kind>/<int:visit_id>/score")
def score_visit(trip_id, kind, visit_id):
    if kind not in ("country", "location"):
        abort(404)
    action = request.form.get("action")
    value = request.form.get("score")
    target = request.form.get("target_id", "")
    if (len(request.form.getlist("action")) != 1 or action not in ("save", "cancel")
            or len(request.form.getlist("target_id")) != 1
            or not target.isascii() or not target.isdecimal() or len(target) > 10):
        abort(400)
    if action == "save" and (len(request.form.getlist("score")) != 1
                             or value not in {str(i) for i in range(1, 11)}):
        abort(400, "평점은 1~10 사이의 정수로 입력해 주세요.")

    with get_connection() as conn, conn.cursor() as cursor:
        try:
            cursor.execute("SELECT trip_id FROM trip_list WHERE trip_id = %s AND is_deleted = 0 FOR UPDATE",
                           (trip_id,))
            if not cursor.fetchone():
                abort(404)
            cursor.execute(
                f"SELECT {kind}_id FROM trip_{kind}_list "
                f"WHERE trip_{kind}_id = %s AND trip_id = %s FOR UPDATE", (visit_id, trip_id),
            )
            row = cursor.fetchone()
            if not row:
                abort(404)
            if row[0] != int(target):
                abort(409, "방문 대상이 변경되었습니다. 새로고침해 주세요.")
            if typed_018() and action=="save":
                cursor.execute(f"SELECT purpose FROM trip_{kind}_purpose_view WHERE trip_{kind}_id=%s", (visit_id,))
                if cursor.fetchone()[0]=="PICK":
                    return jsonify(error="방문 희망에는 평점을 등록할 수 없습니다."),422
            if action == "cancel":
                cursor.execute(f"DELETE FROM trip_{kind}_score WHERE trip_{kind}_id = %s", (visit_id,))
            else:
                cursor.execute(
                    f"INSERT INTO trip_{kind}_score (trip_{kind}_id, {kind}_score) VALUES (%s, %s) "
                    f"ON DUPLICATE KEY UPDATE {kind}_score = %s", (visit_id, int(value), int(value)),
                )
            conn.commit()
        except pymysql.OperationalError as exc:
            conn.rollback()
            if exc.args[0] in (1205, 1213):
                abort(409, VISIT_LOCK_RETRY_MESSAGE)
            raise
    if detail_submission():
        return jsonify(saved=True, score=int(value) if action == "save" else None)
    return redirect(url_for("trip_detail", trip_id=trip_id), code=303)


def visit_conflict(conn):
    conn.rollback()
    message = "방문 정보가 변경되었습니다. 새로고침 후 다시 시도해 주세요."
    return (jsonify(error=message) if detail_submission() else message), 409


def confirm_city_change(conn, visit, target, trip_id):
    discard = request.form.get("discard_draft") == "1"
    token = digest([visit["version"], visit["score"], target, discard])
    if "confirmed_change" in request.form:
        if request.form.getlist("confirmed_change") == [token]:
            return None
        return visit_conflict(conn)
    if not discard and not visit["memo"] and not visit["urls"]:
        if "visit_version" not in request.form:
            return confirm_score_removal(conn, visit, target, "도시", trip_id)
        if not visit["score"]:
            return None
    conn.rollback()
    deleted = []
    if visit["score"]:
        deleted.append(f"기존 평가({visit['score']}점)")
    if visit["memo"]:
        deleted.append("메모")
    if visit["urls"]:
        deleted.append("외부 링크")
    warnings = []
    if deleted:
        warnings.append(f"{', '.join(deleted)} 항목을 삭제하면 복구할 수 없습니다.")
    if discard:
        warnings.append("저장하지 않은 입력 내용도 폐기됩니다." if deleted else "저장하지 않은 입력 내용이 폐기됩니다.")
    message = "\n".join([*warnings, "방문 도시를 변경하시겠습니까?"])
    if detail_submission():
        return jsonify(confirm_change=token, message=message), 409
    return render_template("trips/confirm_score.html", message=message, change=token,
                           trip_id=trip_id), 409


def confirm_score_removal(conn, visit, target_id, label, trip_id):
    if not visit.get("score") or visit["target_id"] == target_id:
        return None
    if request.form.getlist("confirmed_score") == [str(visit["score"])]:
        return None
    conn.rollback()
    message = f"방문 {label}를 변경하면 기존 평가({visit['score']}점)가 삭제되며 복구할 수 없습니다. 변경하시겠습니까?"
    if detail_submission():
        return jsonify(confirm_score=visit["score"], message=message), 409
    return render_template("trips/confirm_score.html", message=message, score=visit["score"],
                           trip_id=trip_id), 409


@app.post("/trips/<int:trip_id>/visits/delete")
def delete_trip_visit(trip_id):
    if not detail_submission():
        return jsonify(error="여행 상세 화면에서 삭제해 주세요."), 400
    kind = request.form.get("kind")
    raw_id = request.form.get("visit_id", "")
    if (kind not in ("country", "location") or len(request.form.getlist("kind")) != 1
            or len(request.form.getlist("visit_id")) != 1 or len(raw_id) > 10
            or not raw_id.isascii() or not raw_id.isdecimal() or not 0 < int(raw_id) <= 2147483647):
        return jsonify(error="방문 기록 번호가 올바르지 않습니다."), 400
    visit_id = int(raw_id)

    conn = None
    try:
        conn = get_connection()
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            if typed_018():
                begin_018_write(cursor)
            cursor.execute(
                "SELECT trip_id FROM trip_list WHERE trip_id = %s AND is_deleted = 0 FOR UPDATE",
                (trip_id,),
            )
            if cursor.fetchone() is None:
                conn.rollback()
                return jsonify(error="여행을 찾을 수 없습니다."), 404
            if typed_018():
                cursor.execute(f"SELECT {kind}_id AS target FROM trip_{kind}_list WHERE trip_{kind}_id=%s AND trip_id=%s",(visit_id,trip_id))
                dest=cursor.fetchone()
                if dest:
                    lock_018_destinations(cursor,kind,[dest["target"]])
            cursor.execute(
                f"SELECT s.{kind}_score AS score FROM trip_{kind}_score s "
                f"JOIN trip_{kind}_list v USING (trip_{kind}_id) "
                f"WHERE v.trip_id = %s AND v.trip_{kind}_id = %s",
                (trip_id, visit_id),
            )
            rating = cursor.fetchone()
            if rating and request.form.getlist("confirmed_score") != [str(rating["score"])]:
                conn.rollback()
                return jsonify(error="평가가 변경되었습니다. 새로고침 후 다시 삭제해 주세요."), 409
            if kind == "location":
                cursor.execute(
                    """SELECT trip_location_id, location_id, location_in, location_out, sort_order, memo
                       FROM trip_location_list WHERE trip_id=%s AND trip_location_id=%s""",
                    (trip_id, visit_id))
                visit = cursor.fetchone()
                if visit:
                    load_details(cursor, trip_id, [visit], visit_id)
                    if (visit["memo"] or visit["urls"] or "visit_version" in request.form) and (
                            request.form.getlist("visit_version") != [visit["version"]]):
                        return visit_conflict(conn)
                    if "visit_version" in request.form and not rating and "confirmed_score" in request.form:
                        return visit_conflict(conn)
            if kind == "country":
                block = country_delete_block(cursor, trip_id, visit_id)
                if block:
                    conn.rollback()
                    return jsonify(error=block[0]), block[1]
                cursor.execute(
                    "DELETE FROM trip_country_list WHERE trip_country_id = %s AND trip_id = %s",
                    (visit_id, trip_id),
                )
            else:
                cursor.execute(
                    "DELETE FROM trip_location_list WHERE trip_location_id = %s AND trip_id = %s",
                    (visit_id, trip_id),
                )
            if cursor.rowcount != 1:
                conn.rollback()
                return jsonify(error="방문 기록을 찾을 수 없거나 이미 삭제되었습니다."), 404
        conn.commit()
        return jsonify(deleted=True)
    except pymysql.MySQLError as exc:
        if conn:
            try:
                conn.rollback()
            except pymysql.MySQLError:
                app.logger.exception("Visit deletion rollback failed")
                return jsonify(error="연결 오류로 삭제 결과를 확인하지 못했습니다. 새로고침해 주세요."), 500
        code = exc.args[0] if exc.args else None
        if code in (1205, 1213):
            return jsonify(error=VISIT_LOCK_RETRY_MESSAGE), 409
        if code == 1451:
            return jsonify(error="다른 데이터가 이 방문 기록을 참조하고 있어 삭제할 수 없습니다."), 409
        app.logger.exception("Visit deletion failed")
        return jsonify(error="삭제 결과를 확인하지 못했습니다. 새로고침 후 확인해 주세요."), 500
    finally:
        if conn:
            conn.close()


def begin_018_write(cursor):
    # Per-destination review locks are acquired after the visit-period check.
    # READ COMMITTED lets review evaluation see earlier committed same-target
    # writes after acquiring that lock, instead of an old RR snapshot.
    cursor.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")


def lock_018_destinations(cursor,kind,ids):
    if kind not in ("country","location"):
        raise ValueError("Invalid review kind")
    for ident in sorted(set(ids)):
        cursor.execute(f"SELECT {kind}_id FROM {kind}_list WHERE {kind}_id=%s FOR UPDATE",(ident,))
        cursor.fetchall()


def lock_018_trip_destinations(cursor,trip_id):
    # Consistent order: countries then locations, IDs ascending.
    for kind in ("country","location"):
        cursor.execute(f"SELECT DISTINCT {kind}_id AS target FROM trip_{kind}_list WHERE trip_id=%s",(trip_id,))
        lock_018_destinations(cursor,kind,[r["target"] for r in cursor.fetchall()])


def visit_purpose_input(original=None):
    from purpose_018 import purpose
    return purpose(request.form.get("visit_purpose", (original or {}).get("visit_purpose")), nullable=True)


def check_018_reviews(conn, cursor, kind, visit_id, child_ids=()):
    from review_018 import verify_new_reviews, verify_trip_reviews, verify_country_and_children
    try:
        choices = json.loads(request.form.get("review_choices", "{}"))
        if not isinstance(choices, dict):
            raise ValueError()
    except ValueError:
        conn.rollback()
        return jsonify(error="중복 검토 입력을 확인해 주세요."), 422
    if kind=="trip":
        pending=verify_trip_reviews(cursor,visit_id,choices)
    elif child_ids:
        pending=verify_country_and_children(cursor,visit_id,child_ids,choices)
    else:
        pending=verify_new_reviews(cursor,kind,visit_id,choices)
    if pending:
        conn.rollback()
        if detail_submission() or request.args.get("modal")=="edit":
            return jsonify(error="중복 후보를 확인해 주세요.", review_candidates=pending), 409
        return render_template("trips/confirm_review.html", candidates=pending), 409
    return None


@app.post("/trips/<int:trip_id>/urls")
def update_trip_urls(trip_id):
    form = request.form
    if (set(form) != {"urls", "trip_urls_version"} or request.files
            or any(len(form.getlist(k)) != 1 for k in form) or not form["trip_urls_version"]):
        return jsonify(error="링크 목록과 버전을 한 번씩 전달해 주세요."), 422
    conn = get_connection()
    try:
        # Discard any snapshot from connection setup. All URL writers serialize
        # on the parent; the first consistent read must follow that lock.
        conn.rollback()
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            cursor.execute("SELECT trip_id FROM trip_list WHERE trip_id=%s AND is_deleted=0 FOR UPDATE",
                           (trip_id,))
            if not cursor.fetchone():
                conn.rollback()
                abort(404)
            # A child range lock can deadlock inserts for unrelated trips in the same gap.
            existing, version = load_trip_urls(cursor, trip_id)
            if form["trip_urls_version"] != version:
                conn.rollback()
                return jsonify(error="여행 링크가 변경되었습니다. 새로고침 후 다시 시도해 주세요."), 409
            try:
                rows = parse_trip_urls(form["urls"], existing)
            except ValueError as exc:
                conn.rollback()
                return jsonify(error=str(exc)), 422
            save_trip_urls(cursor, trip_id, existing, rows)
        conn.commit()
        return jsonify(saved=True)
    except pymysql.MySQLError as exc:
        conn.rollback()
        if exc.args[0] in (1205, 1213):
            return jsonify(error=VISIT_LOCK_RETRY_MESSAGE), 409
        if exc.args[0] == 1146:
            return jsonify(error="여행 링크 기능을 사용할 수 없습니다."), 503
        raise
    finally:
        conn.close()


@app.route("/trips/<int:trip_id>", methods=["GET", "POST"])
def trip_detail(trip_id, *, retry_notice=False):
    conn = get_connection()
    saving = request.method == "POST" and not retry_notice
    action = request.form.get("action") if request.method == "POST" else None
    error = VISIT_LOCK_RETRY_MESSAGE if retry_notice else None
    add_form_data = request.form if action == "add" else {}
    edit_form_data = request.form if action == "edit" else {}
    editing_trip_country_id = edit_form_data.get("trip_country_id", type=int) if edit_form_data else None
    lock_failed = False

    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            if saving and typed_018():
                begin_018_write(cursor)
            # On save the parent lock must precede the first consistent read.
            cursor.execute(
                f"""
                SELECT trip_id, trip_name, trip_memo, in_date, out_date, stayed_day, calendar_visible_yn{', trip_type' if typed_018() else ''}
                FROM trip_list
                WHERE trip_id = %s AND is_deleted = 0
                """ + (" FOR UPDATE" if saving else ""),
                (trip_id,),
            )
            trip = cursor.fetchone()

            if trip is None:
                abort(404)

            if request.method == "GET" and request.args.get("modal") == "detail":
                return render_template("trips/_detail.html", trip=trip, trip_context=trip_modal_context())

            if saving:
                country_id = request.form.get("country_id", "").strip()
                in_date_value = request.form.get("in_date", "").strip()
                out_date_value = request.form.get("out_date", "").strip()
                in_date, in_date_valid = parse_optional_date(in_date_value)
                out_date, out_date_valid = parse_optional_date(out_date_value)

                if action == "edit":
                    trip_country_id = request.form.get("trip_country_id", "").strip()
                    if not trip_country_id.isdigit():
                        abort(404)
                    editing_trip_country_id = int(trip_country_id)
                    cursor.execute(
                        f"""
                        SELECT trip_country_id, country_id AS target_id, country_score AS score{", visit_purpose, in_date, out_date" if typed_018() else ""}
                        FROM trip_country_list
                        LEFT JOIN trip_country_score USING (trip_country_id)
                        WHERE trip_country_id = %s AND trip_id = %s
                        """,
                        (editing_trip_country_id, trip_id),
                    )
                    original_visit = cursor.fetchone()
                    if original_visit is None:
                        abort(404)
                elif action != "add":
                    abort(400)

                if typed_018():
                    try:
                        override = visit_purpose_input(original_visit if action == "edit" else None)
                    except ValueError as exc:
                        return jsonify(error=str(exc)),422

                if not country_id.isdigit():
                    error = "국가를 선택해 주세요."
                elif not in_date_valid or not out_date_valid:
                    error = "올바른 시작일과 종료일을 입력해 주세요."
                elif in_date is not None and out_date is not None and in_date > out_date:
                    error = "시작일은 종료일보다 늦을 수 없습니다."
                else:
                    cursor.execute(
                        "SELECT country_id FROM country_list WHERE country_id = %s",
                        (int(country_id),),
                    )
                    if cursor.fetchone() is None:
                        error = "등록된 국가를 선택해 주세요."
                    elif has_visit_period_conflict(
                        cursor, "country", trip_id, int(country_id), in_date, out_date,
                        editing_trip_country_id,
                    ):
                        error = "이 여행에 같은 국가의 중복되거나 겹치는 방문 기간이 있습니다."
                    else:
                        stayed_day = calculate_stayed_day(in_date, out_date)
                        try:
                            affected_children=set()
                            if typed_018():
                                targets=[int(country_id)]
                                if action=="edit": targets.append(original_visit["target_id"])
                                lock_018_destinations(cursor,"country",targets)
                                if action=="edit":
                                    cursor.execute("""SELECT location_id AS target, location_in, location_out
                                                      FROM trip_location_list WHERE trip_country_id=%s""",
                                                   (editing_trip_country_id,))
                                    children = cursor.fetchall()
                                    changed = (original_visit["in_date"], original_visit["out_date"]) != (in_date, out_date)
                                    if changed and any(outside_country_period(
                                            in_date, out_date, child["location_in"], child["location_out"])
                                            for child in children):
                                        conn.rollback()
                                        message = "새 국가 방문 기간을 벗어나는 도시 일정이 있습니다. 도시 날짜나 방문 회차를 먼저 수정해 주세요."
                                        return (jsonify(error=message) if detail_submission() else message), 422
                                    lock_018_destinations(cursor,"location",[r["target"] for r in children])
                            if action == "add":
                                cursor.execute(
                                    """
                                    INSERT INTO trip_country_list
                                        (trip_id, country_id, in_date, out_date, stayed_day)
                                    VALUES (%s, %s, %s, %s, %s)
                                    """,
                                    (
                                        trip_id,
                                        int(country_id),
                                        in_date,
                                        out_date,
                                        stayed_day,
                                    ),
                                )
                                if typed_018():
                                    editing_trip_country_id = cursor.lastrowid
                            else:
                                confirmation = confirm_score_removal(
                                    conn, original_visit, int(country_id), "국가", trip_id,
                                )
                                if confirmation:
                                    return confirmation
                                if typed_018() and (original_visit["target_id"] != int(country_id) or original_visit["visit_purpose"] != override):
                                    from review_018 import invalidate_review
                                    invalidate_review(cursor, "country", editing_trip_country_id)
                                    cursor.execute("SELECT trip_location_id FROM trip_location_list WHERE trip_country_id=%s", (editing_trip_country_id,))
                                    for child in cursor.fetchall():
                                        affected_children.add(child["trip_location_id"])
                                        invalidate_review(cursor,"location",child["trip_location_id"])
                                elif typed_018() and (original_visit["in_date"],original_visit["out_date"])!=(in_date,out_date):
                                    from review_018 import reconsider_review
                                    reconsider_review(cursor,"country",editing_trip_country_id)
                                cursor.execute(
                                    """
                                    DELETE s FROM trip_country_score s
                                    JOIN trip_country_list v USING (trip_country_id)
                                    WHERE v.trip_country_id = %s AND v.trip_id = %s AND v.country_id <> %s
                                    """,
                                    (editing_trip_country_id, trip_id, int(country_id)),
                                )
                                cursor.execute(
                                    """
                                    UPDATE trip_country_list
                                    SET country_id = %s,
                                        in_date = %s,
                                        out_date = %s,
                                        stayed_day = %s
                                    WHERE trip_country_id = %s AND trip_id = %s
                                    """,
                                    (
                                        int(country_id),
                                        in_date,
                                        out_date,
                                        stayed_day,
                                        editing_trip_country_id,
                                        trip_id,
                                    ),
                                )
                            if typed_018():
                                cursor.execute("UPDATE trip_country_list SET visit_purpose=%s WHERE trip_country_id=%s", (override,editing_trip_country_id))
                                response = check_018_reviews(conn,cursor,"country",editing_trip_country_id,affected_children)
                                if response:
                                    return response
                            conn.commit()
                            if detail_submission():
                                return jsonify(saved=True)
                            return redirect(f"/trips/{trip_id}")
                        except pymysql.err.IntegrityError as exc:
                            conn.rollback()
                            if typed_018() and exc.args[0] in (1451,1452):
                                return jsonify(error="연결된 도시의 국가 귀속을 먼저 변경해 주세요."),409
                            if exc.args[0] != 1062:
                                raise
                            error = "이 여행에 같은 국가와 날짜의 방문 기록이 이미 있습니다."

            if error and detail_submission():
                return jsonify(error=error), 422

            cursor.execute(
                """
                SELECT country_id,
                       COALESCE(NULLIF(country_name_ko, ''), country_name) AS country_name
                FROM country_list
                ORDER BY COALESCE(NULLIF(country_name_ko, ''), country_name)
                """
            )
            countries = cursor.fetchall()
            trip_countries, cities = load_timeline(cursor, trip_id)
            cursor.execute(
                """
                SELECT l.country_id, l.location_id,
                       COALESCE(NULLIF(l.location_name_ko, ''), l.location_name) AS location_name
                FROM location_list l
                WHERE l.country_id IN (SELECT country_id FROM trip_country_list WHERE trip_id = %s)
                ORDER BY location_name, l.location_id
                """,
                (trip_id,),
            )
            options = cursor.fetchall()
            load_details(cursor, trip_id, cities)
            try:
                trip_urls, trip_urls_version = load_trip_urls(cursor, trip_id)
            except pymysql.ProgrammingError as exc:
                if exc.args[0] != 1146:
                    raise
                # Keep existing details available during a staggered 019 rollout.
                trip_urls, trip_urls_version = None, None
    except pymysql.err.OperationalError as exc:
        if not saving or exc.args[0] not in (1213, 1205):
            raise
        conn.rollback()
        lock_failed = True
    finally:
        conn.close()

    if lock_failed:
        return trip_detail(trip_id, retry_notice=True)

    pending = group_trip_cities(trip_countries, cities)
    order_version, order_groups = timeline_order(trip_countries, cities, pending)
    # Classify before separating warnings so deletion and card counts agree.
    mismatches = [city for city in cities if city.get("mismatch")]
    return render_template(
        "trips/detail.html",
        trip_urls=trip_urls, trip_urls_version=trip_urls_version,
        trip=trip,
        trip_countries=trip_countries,
        pending=pending,
        order_version=order_version, order_groups=order_groups,
        mismatches=mismatches,
        city_count=len({city["location_id"] for city in cities}),
        options=options,
        countries=countries,
        error=error,
        add_form_data=add_form_data,
        edit_form_data=edit_form_data,
        editing_trip_country_id=editing_trip_country_id,
    )


@app.route("/trips/<int:trip_id>/countries/<int:country_id>/locations", methods=["GET", "POST"])
def trip_locations(trip_id, country_id, *, retry_notice=False):
    conn = get_connection()
    saving = request.method == "POST" and not retry_notice
    action = request.form.get("action") if request.method == "POST" else None
    error = VISIT_LOCK_RETRY_MESSAGE if retry_notice else None
    add_form_data = request.form if action == "add" else {}
    edit_form_data = request.form if action == "edit" else {}
    editing_trip_location_id = edit_form_data.get("trip_location_id", type=int) if edit_form_data else None
    lock_failed = False

    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            if saving:
                if typed_018():
                    begin_018_write(cursor)
                # Use the same parent lock as country saves before any consistent read.
                cursor.execute(
                    "SELECT trip_id FROM trip_list WHERE trip_id = %s AND is_deleted = 0 FOR UPDATE",
                    (trip_id,),
                )
                if cursor.fetchone() is None:
                    abort(404)
            cursor.execute(
                """
                SELECT
                    t.trip_id,
                    t.trip_name,
                    t.in_date AS trip_in_date,
                    t.out_date AS trip_out_date,
                    tc.trip_country_id,
                    tc.in_date AS country_in_date,
                    tc.out_date AS country_out_date,
                    c.country_id,
                    COALESCE(NULLIF(c.country_name_ko, ''), c.country_name) AS country_name
                FROM trip_country_list tc
                INNER JOIN trip_list t
                    ON tc.trip_id = t.trip_id
                INNER JOIN country_list c
                    ON tc.country_id = c.country_id
                WHERE tc.trip_id = %s
                  AND tc.country_id = %s
                  AND t.is_deleted = 0
                ORDER BY tc.trip_country_id
                LIMIT 1
                """,
                (trip_id, country_id),
            )
            trip_country = cursor.fetchone()

            if trip_country is None:
                abort(404)

            parent_options = []
            if typed_018():
                cursor.execute("SELECT trip_country_id AS visit_id, trip_id, country_id, in_date AS `start`, out_date AS `end` FROM trip_country_list WHERE trip_id=%s AND country_id=%s ORDER BY trip_country_id", (trip_id,country_id))
                parent_options=cursor.fetchall()
            if saving:
                location_id = request.form.get("location_id", "").strip()
                location_in_value = request.form.get("location_in", "").strip()
                location_out_value = request.form.get("location_out", "").strip()
                location_in, location_in_valid = parse_optional_date(location_in_value)
                location_out, location_out_valid = parse_optional_date(location_out_value)

                if action == "edit":
                    trip_location_id = request.form.get("trip_location_id", "").strip()
                    if not trip_location_id.isdigit():
                        abort(404)
                    editing_trip_location_id = int(trip_location_id)
                    cursor.execute(
                        f"""
                        SELECT trip_location_id, location_id, location_id AS target_id, location_score AS score,
                               location_in, location_out, sort_order, memo{", trip_country_id, visit_purpose" if typed_018() else ""}
                        FROM trip_location_list
                        LEFT JOIN trip_location_score USING (trip_location_id)
                        WHERE trip_location_id = %s
                          AND trip_id = %s
                          AND country_id = %s
                        """,
                        (editing_trip_location_id, trip_id, country_id),
                    )
                    original_visit = cursor.fetchone()
                    if original_visit is None:
                        abort(404)
                    load_details(cursor, trip_id, [original_visit], editing_trip_location_id)
                    if any(k in request.form for k in ("visit_version", "memo", "urls")) and (
                            request.form.getlist("visit_version") != [original_visit["version"]]):
                        return visit_conflict(conn)
                elif action != "add":
                    abort(400)

                if typed_018():
                    from purpose_018 import classify_parent
                    try:
                        override = visit_purpose_input(original_visit if action == "edit" else None)
                        if "trip_country_id" in request.form:
                            raw = request.form.get("trip_country_id")
                            if raw=="auto":
                                parent_id,_=classify_parent(dict(trip_id=trip_id,country_id=country_id,start=location_in,end=location_out),parent_options)
                            else:
                                parent_id = int(raw) if raw else None
                        elif action=="edit":
                            parent_id=original_visit["trip_country_id"]
                        else:
                            parent_id,_=classify_parent(dict(trip_id=trip_id,country_id=country_id,start=location_in,end=location_out),parent_options)
                        parent = next((row for row in parent_options if row["visit_id"] == parent_id), None)
                        if parent_id is not None and parent is None:
                            raise ValueError("같은 여행·국가의 방문 회차를 선택해 주세요.")
                    except (ValueError,TypeError) as exc:
                        return jsonify(error=str(exc)),422

                existing = original_visit["urls"] if action == "edit" else []
                write_memo = "memo" in request.form
                try:
                    memo, urls = parse_details(request.form, existing, location_in, location_out)
                except ValueError as exc:
                    conn.rollback()
                    return (jsonify(error=str(exc)) if detail_submission() else str(exc)), 422

                if not location_id.isdigit():
                    error = "도시를 선택해 주세요."
                elif not location_in_valid or not location_out_valid:
                    error = "올바른 도시 도착일과 출발일을 입력해 주세요."
                elif location_in is not None and location_out is not None and location_in > location_out:
                    error = "도시 도착일은 출발일보다 늦을 수 없습니다."
                elif typed_018() and parent and outside_country_period(
                        parent["start"], parent["end"], location_in, location_out):
                    error = "도시 도착일과 출발일은 선택한 국가 방문 기간 안에서 입력해 주세요."
                else:
                    cursor.execute(
                        """
                        SELECT location_id
                        FROM location_list
                        WHERE location_id = %s AND country_id = %s
                        """,
                        (int(location_id), country_id),
                    )
                    if cursor.fetchone() is None:
                        error = "선택한 국가에 등록된 도시를 선택해 주세요."
                    elif has_visit_period_conflict(
                        cursor, "location", trip_id, int(location_id), location_in, location_out,
                        editing_trip_location_id,
                    ):
                        error = "이 여행에 같은 도시의 중복되거나 겹치는 방문 기간이 있습니다."
                    else:
                        stayed_day = calculate_stayed_day(location_in, location_out)
                        if typed_018():
                            targets=[int(location_id)]
                            if action=="edit": targets.append(original_visit["location_id"])
                            lock_018_destinations(cursor,"country",[country_id])
                            lock_018_destinations(cursor,"location",targets)
                        if action == "add":
                            cursor.execute(
                                """
                                INSERT INTO trip_location_list
                                    (trip_id, country_id, location_id, location_in, location_out, stayed_day)
                                VALUES (%s, %s, %s, %s, %s, %s)
                                """,
                                (
                                    trip_id,
                                    country_id,
                                    int(location_id),
                                    location_in,
                                    location_out,
                                    stayed_day,
                                ),
                            )
                            if typed_018() or "memo" in request.form or urls is not None:
                                editing_trip_location_id = cursor.lastrowid
                        else:
                            if original_visit["location_id"] != int(location_id):
                                write_memo = True
                                confirmation = confirm_city_change(conn, original_visit, int(location_id), trip_id)
                                if confirmation:
                                    return confirmation
                                memo, urls = None, []
                            elif "confirmed_change" in request.form:
                                return visit_conflict(conn)
                            if typed_018() and (original_visit["location_id"] != int(location_id) or original_visit["trip_country_id"] != parent_id or original_visit["visit_purpose"] != override):
                                from review_018 import invalidate_review
                                invalidate_review(cursor,"location",editing_trip_location_id)
                            elif typed_018() and (original_visit["location_in"],original_visit["location_out"])!=(location_in,location_out):
                                from review_018 import reconsider_review
                                reconsider_review(cursor,"location",editing_trip_location_id)
                            cursor.execute(
                                """
                                DELETE s FROM trip_location_score s
                                JOIN trip_location_list v USING (trip_location_id)
                                WHERE v.trip_location_id = %s AND v.trip_id = %s AND v.location_id <> %s
                                """,
                                (editing_trip_location_id, trip_id, int(location_id)),
                            )
                            # MySQL evaluates single-table SET assignments left to right.
                            # Compare the old location_in before assigning its new value.
                            cursor.execute(
                                """
                                UPDATE trip_location_list
                                SET sort_order = IF(location_in <=> %s, sort_order, NULL),
                                    location_id = %s,
                                    location_in = %s,
                                    location_out = %s,
                                    stayed_day = %s
                                WHERE trip_location_id = %s
                                  AND trip_id = %s
                                  AND country_id = %s
                                """,
                                (
                                    location_in,
                                    int(location_id),
                                    location_in,
                                    location_out,
                                    stayed_day,
                                    editing_trip_location_id,
                                    trip_id,
                                    country_id,
                                ),
                            )
                        if typed_018():
                            cursor.execute("UPDATE trip_location_list SET trip_country_id=%s,visit_purpose=%s WHERE trip_location_id=%s",(parent_id,override,editing_trip_location_id))
                            response=check_018_reviews(conn,cursor,"location",editing_trip_location_id)
                            if response:
                                return response
                        if write_memo:
                            cursor.execute("UPDATE trip_location_list SET memo=%s WHERE trip_location_id=%s",
                                           (memo, editing_trip_location_id))
                        save_urls(cursor, editing_trip_location_id, existing, urls)
                        conn.commit()
                        if detail_submission():
                            return jsonify(saved=True)
                        return redirect(f"/trips/{trip_id}/countries/{country_id}/locations")

            if error and detail_submission():
                return jsonify(error=error), 422

            cursor.execute(
                """
                SELECT location_id,
                       COALESCE(NULLIF(location_name_ko, ''), location_name) AS location_name
                FROM location_list
                WHERE country_id = %s
                ORDER BY COALESCE(NULLIF(location_name_ko, ''), location_name)
                """,
                (country_id,),
            )
            locations = cursor.fetchall()

            cursor.execute(
                f"""
                SELECT
                    tl.trip_location_id,
                    tl.location_id, tl.memo, tl.sort_order,
                    COALESCE(NULLIF(l.location_name_ko, ''), l.location_name) AS location_name,
                    tl.location_in,
                    tl.location_out,
                    tl.stayed_day{", tl.trip_country_id, tl.visit_purpose" if typed_018() else ""}
                FROM trip_location_list tl
                INNER JOIN location_list l
                    ON tl.location_id = l.location_id
                WHERE tl.trip_id = %s
                  AND tl.country_id = %s
                ORDER BY tl.location_in, tl.sort_order IS NULL, tl.sort_order, tl.trip_location_id
                """,
                (trip_id, country_id),
            )
            visited_locations = cursor.fetchall()
            if visited_locations:
                load_details(cursor, trip_id, visited_locations, country_id=country_id)
    except pymysql.MySQLError as exc:
        conn.rollback()
        if not saving or exc.args[0] not in (1213, 1205):
            raise
        lock_failed = True
    finally:
        conn.close()

    if lock_failed:
        return trip_locations(trip_id, country_id, retry_notice=True)

    return render_template(
        "trips/locations.html",
        trip_country=trip_country,
        parent_options=parent_options,
        locations=locations,
        trip_locations=visited_locations,
        error=error,
        add_form_data=add_form_data,
        edit_form_data=edit_form_data,
        editing_trip_location_id=editing_trip_location_id,
    )


@app.route("/trips")
def trips():
    sort_columns = {
        "id": "trip_id",
        "name": "trip_name",
        "in_date": "in_date",
        "out_date": "out_date",
        "stayed_day": "stayed_day",
    }
    sort = request.args.get("sort", "id")
    direction = request.args.get("direction", "desc")

    if sort not in sort_columns:
        sort = "id"
    if direction not in {"asc", "desc"}:
        direction = "desc"

    filters = {
        "trip_name": request.args.get("trip_name", "").strip(),
        "in_date": request.args.get("in_date", "").strip(),
        "out_date": request.args.get("out_date", "").strip(),
        "period_start": request.args.get("period_start", "").strip(),
        "period_end": request.args.get("period_end", "").strip(),
    }
    where_clauses = ["is_deleted = 0"]
    query_params = []

    if filters["trip_name"]:
        where_clauses.append("trip_name LIKE %s")
        query_params.append(f"%{filters['trip_name']}%")

    in_date = parse_date(filters["in_date"])
    out_date = parse_date(filters["out_date"])
    period_start = parse_date(filters["period_start"])
    period_end = parse_date(filters["period_end"])

    if in_date:
        where_clauses.append("in_date = %s")
        query_params.append(in_date)
    if out_date:
        where_clauses.append("out_date = %s")
        query_params.append(out_date)
    if period_start:
        where_clauses.append("out_date >= %s")
        query_params.append(period_start)
    if period_end:
        where_clauses.append("in_date <= %s")
        query_params.append(period_end)

    where_sql = "WHERE " + " AND ".join(where_clauses)
    conn = get_connection()

    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            cursor.execute(
                f"""
                SELECT trip_id, trip_name, trip_memo, in_date, out_date, stayed_day
                FROM trip_list
                {where_sql}
                ORDER BY {sort_columns[sort]} {direction.upper()}, trip_id DESC
                """,
                query_params,
            )
            trips = cursor.fetchall()
    finally:
        conn.close()

    return render_template(
        "trips/list.html",
        trips=trips,
        filters=filters,
        sort=sort,
        direction=direction,
    )


def calendar_visibility():
    values = request.form.getlist("calendar_visible_yn")
    if not values:
        return "N"  # Unchecked checkbox
    return values[0] if len(values) == 1 and values[0] in ("Y", "N") else None


@app.route("/trips/add", methods=["GET", "POST"])
def add_trip():
    modal = "add" if request.args.get("modal") == "add" else None
    error = None

    if request.method == "POST":
        trip_name = request.form.get("trip_name", "").strip()
        trip_memo = request.form.get("trip_memo", "").strip() or None
        in_date = parse_date(request.form.get("in_date", "").strip())
        out_date = parse_date(request.form.get("out_date", "").strip())

        trip_type = request.form.get("trip_type", "TRIP")
        if typed_018():
            from purpose_018 import purpose
            try:
                purpose(trip_type)
            except ValueError as exc:
                return jsonify(error=str(exc)),422
            if any(request.form.get(k, "").strip() and v is None for k,v in (("in_date",in_date),("out_date",out_date))):
                return jsonify(error="올바른 날짜를 입력해 주세요."),422
        visibility = calendar_visibility()
        if visibility is None:
            error = "만년달력 표시 값은 Y 또는 N이어야 합니다."
        elif not trip_name:
            error = "여행 이름을 입력해 주세요."
        elif len(trip_name) > 100:
            error = "여행 이름은 100자 이하로 입력해 주세요."
        elif (in_date is None or out_date is None) and (not typed_018() or trip_type in ("TRIP","WORK")):
            error = "시작일과 종료일을 입력해 주세요."
        elif in_date is not None and out_date is not None and in_date > out_date:
            error = "시작일은 종료일보다 늦을 수 없습니다."
        else:
            stayed_day = calculate_stayed_day(in_date,out_date)
            conn = get_connection()
            try:
                with conn.cursor() as cursor:
                    if typed_018():
                        cursor.execute("INSERT INTO trip_list(trip_name,trip_memo,in_date,out_date,stayed_day,calendar_visible_yn,trip_type) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                                       (trip_name,trip_memo,in_date,out_date,stayed_day,visibility,trip_type))
                    else:
                        cursor.execute(
                            """
                            INSERT INTO trip_list
                                (trip_name, trip_memo, in_date, out_date, stayed_day, calendar_visible_yn)
                            VALUES (%s, %s, %s, %s, %s, %s)
                            """,
                            (trip_name, trip_memo, in_date, out_date, stayed_day, visibility),
                        )
                    if modal:
                        detail_url = url_for("trip_detail", trip_id=cursor.lastrowid, modal="detail")
                conn.commit()
            finally:
                conn.close()

            return redirect(detail_url, code=303) if modal else redirect("/trips")

    return render_template(
        "trips/_form.html" if modal else "trips/add.html",
        error=error,
        form_data=request.form,
        adding=True,
        modal=modal,
    )


@app.route("/trips/<int:trip_id>/edit", methods=["GET", "POST"])
def edit_trip(trip_id):
    modal = "edit" if request.args.get("modal") == "edit" else None
    trip_context = trip_modal_context() if modal else {}
    conn = get_connection()
    error = None

    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            if request.method == "POST" and typed_018():
                begin_018_write(cursor)
            cursor.execute(
                f"""
                SELECT trip_id, trip_name, trip_memo, in_date, out_date, stayed_day, calendar_visible_yn{', trip_type' if typed_018() else ''}
                FROM trip_list
                WHERE trip_id = %s AND is_deleted = 0
                """ + (" FOR UPDATE" if typed_018() and request.method=="POST" else ""),
                (trip_id,),
            )
            trip = cursor.fetchone()

            if trip is None:
                abort(404)

            if request.method == "POST":
                trip_name = request.form.get("trip_name", "").strip()
                trip_memo = request.form.get("trip_memo", "").strip() or None
                in_date_value = request.form.get("in_date", "").strip()
                out_date_value = request.form.get("out_date", "").strip()
                in_date = parse_date(in_date_value)
                out_date = parse_date(out_date_value)

                trip_type = request.form.get("trip_type", trip.get("trip_type","TRIP") if typed_018() else "TRIP")
                if typed_018():
                    from purpose_018 import purpose
                    try:
                        purpose(trip_type)
                    except ValueError as exc:
                        return jsonify(error=str(exc)),422
                    if any(request.form.get(k, "").strip() and v is None for k,v in (("in_date",in_date),("out_date",out_date))):
                        return jsonify(error="올바른 날짜를 입력해 주세요."),422
                visibility = calendar_visibility()
                if visibility is None:
                    error = "만년달력 표시 값은 Y 또는 N이어야 합니다."
                elif not trip_name:
                    error = "여행 이름을 입력해 주세요."
                elif len(trip_name) > 100:
                    error = "여행 이름은 100자 이하로 입력해 주세요."
                elif (in_date is None or out_date is None) and (not typed_018() or trip_type in ("TRIP","WORK")):
                    error = "시작일과 종료일을 입력해 주세요."
                elif in_date is not None and out_date is not None and in_date > out_date:
                    error = "시작일은 종료일보다 늦을 수 없습니다."
                else:
                    stayed_day = calculate_stayed_day(in_date,out_date)
                    if typed_018():
                        from review_018 import invalidate_trip_reviews, reconsider_trip_reviews
                        type_changed=trip.get("trip_type")!=trip_type
                        dates_changed=(trip["in_date"],trip["out_date"])!=(in_date,out_date)
                        if type_changed or dates_changed:
                            lock_018_trip_destinations(cursor,trip_id)
                        if type_changed:
                            invalidate_trip_reviews(cursor,trip_id)
                        elif dates_changed:
                            reconsider_trip_reviews(cursor,trip_id)
                        cursor.execute("UPDATE trip_list SET trip_name=%s,trip_memo=%s,in_date=%s,out_date=%s,stayed_day=%s,calendar_visible_yn=%s,trip_type=%s WHERE trip_id=%s AND is_deleted=0",
                                       (trip_name,trip_memo,in_date,out_date,stayed_day,visibility,trip_type,trip_id))
                        if type_changed or dates_changed:
                            response=check_018_reviews(conn,cursor,"trip",trip_id)
                            if response:
                                return response
                    else:
                        cursor.execute(
                            """
                            UPDATE trip_list
                            SET trip_name = %s,
                                trip_memo = %s,
                                in_date = %s,
                                out_date = %s,
                                stayed_day = %s,
                                calendar_visible_yn = %s
                            WHERE trip_id = %s AND is_deleted = 0
                            """,
                            (
                                trip_name,
                                trip_memo,
                                in_date,
                                out_date,
                                stayed_day,
                                visibility,
                                trip_id,
                            ),
                        )
                    conn.commit()
                    if detail_submission():
                        return jsonify(saved=True)
                    if modal:
                        return redirect(
                            url_for("trip_detail", trip_id=trip_id, modal="detail", **trip_context),
                            code=303,
                        )
                    return redirect("/trips")

                if error and detail_submission():
                    return jsonify(error=error), 422

                form_data = {
                    "trip_name": trip_name,
                    "trip_memo": trip_memo or "",
                    "calendar_visible_yn": visibility,
                    "trip_type": trip_type,
                    "in_date": in_date_value,
                    "out_date": out_date_value,
                }
            else:
                form_data = trip
    finally:
        conn.close()

    return render_template(
        "trips/_form.html" if modal else "trips/edit.html",
        trip=trip,
        trip_context=trip_context,
        error=error,
        form_data=form_data,
        modal=modal,
    )


@app.route("/trips/<int:trip_id>/delete", methods=["POST"])
def delete_trip(trip_id):
    conn = get_connection()

    try:
        if typed_018():
            with conn.cursor(pymysql.cursors.DictCursor) as cursor:
                begin_018_write(cursor)
                cursor.execute("SELECT trip_id FROM trip_list WHERE trip_id=%s AND is_deleted=0 FOR UPDATE",(trip_id,))
                if cursor.fetchone():
                    lock_018_trip_destinations(cursor,trip_id)
                    from review_018 import invalidate_trip_reviews
                    invalidate_trip_reviews(cursor,trip_id)
        with conn.cursor() as cursor:
            cursor.execute(
                """
                UPDATE trip_list
                SET is_deleted = 1
                WHERE trip_id = %s AND is_deleted = 0
                """,
                (trip_id,),
            )
        conn.commit()
    finally:
        conn.close()

    if request.args.get("modal") == "delete":
        return "", 204
    return redirect("/trips")

if __name__ == "__main__":
    app.run(debug=True)
