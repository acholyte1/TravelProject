from datetime import datetime
from decimal import Decimal, InvalidOperation

from flask import abort, jsonify, render_template, request

from controllers.inputs import detail_filter_ids, format_average_score
from services import explore


def home():
    return render_template("index.html")


def travel():
    return render_template("travel.html")


def calendar_page():
    from calendar import monthrange
    from datetime import timedelta, timezone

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
    days, incomplete, error = explore.month(month, filters)
    template = "_calendar_results.html" if request.headers.get("X-Calendar-Results") == "1" else "calendar.html"
    return render_template(template, month=month, selected_day=selected_day, params=params, filters=filters,
                           days=days, entries=days[selected_day], incomplete=incomplete,
                           today=today, error=error), (503 if error else 200)


def travel_options():
    calendar_only = request.args.get("scope") == "calendar"
    dashboard_scope = request.args.get("scope") == "dashboard"
    options = explore.options(calendar_only, dashboard_scope)
    if options is None:
        return jsonify(error="상세 필터 목록을 불러오지 못했습니다."), 503
    return jsonify(options)


def travel_search():
    query = request.args.get("q", "").strip()
    kind = request.args.get("kind", "all").strip()
    region = request.args.get("region", "").strip()
    status = request.args.get("status", "").strip()
    sort = request.args.get("sort", "name").strip()
    direction = request.args.get("direction", "asc").strip()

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

    try:
        filters = detail_filter_ids()
    except ValueError:
        return jsonify(error="상세 필터 ID가 올바르지 않습니다."), 400
    items = explore.search(query, kind, region, status, sort, direction, min_score, max_score, filters)
    if items is None:
        return jsonify({"error": "여행 기록을 검색하지 못했습니다. 잠시 후 다시 시도해 주세요."}), 503
    for item in items:
        item["avg_score_display"] = format_average_score(item.get("avg_score"))
    return jsonify({"items": items, "total": len(items)})
