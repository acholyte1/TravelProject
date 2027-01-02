from flask import abort, jsonify, redirect, url_for, make_response, render_template, request

from controllers.inputs import detail_filter_ids
from dashboard_018 import STATUS_LABELS, YEAR_METRICS
from services import reviews, stats as service


def dashboard_page():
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
    stats, years, regions, error = service.dashboard(filters)
    template = "_dashboard_results.html" if request.headers.get("X-Dashboard-Results") == "1" else "dashboard.html"
    response = make_response((render_template(template, stats=stats, filters=filters,
                                                  years=years, regions=regions, statuses=STATUS_LABELS,
                                                  year_metrics=YEAR_METRICS, error=error), 503 if error else 200))
    response.vary.add("X-Dashboard-Results")
    response.headers["Cache-Control"] = "no-store"
    return response


def review_visits_018():
    if request.method == "POST":
        outcome, error = reviews.decide(request.form)
        if outcome == "changed":
            return jsonify(error=error), 409
        if outcome == "invalid":
            return jsonify(error=error), 422
        return redirect(url_for("review_visits_018"), code=303)
    return render_template("dashboard_reviews.html", candidates=reviews.list_candidates())
