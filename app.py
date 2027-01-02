import json
import os

from flask import Flask, jsonify, render_template, request

from controllers import explore, inputs, masters, stats, trips as trip_pages, visits
from db import DatabaseCompatibilityError, invalidate_on_error


app = Flask(__name__)
app.config["TRAVEL_018_REVIEW_ONLY"] = os.getenv("TRAVEL_018_REVIEW_ONLY") == "1"


@app.before_request
def review_only_018():
    if app.config["TRAVEL_018_REVIEW_ONLY"]:
        if request.endpoint in {"static","review_visits_018"}:
            return None
        return render_template("018_maintenance.html"),503


@app.context_processor
def purpose_context():
    from purpose_018 import PURPOSE_LABELS
    return dict(visit_status_labels=PURPOSE_LABELS)


@app.teardown_request
def invalidate_failed_schema(error):
    invalidate_on_error(error)


@app.errorhandler(DatabaseCompatibilityError)
def incompatible_database(error):
    messages = {
        "unconverted": "018 전환이 필요한 데이터베이스입니다.",
        "incomplete": "018 데이터베이스 구조 또는 전환 상태가 불완전합니다.",
        "target": "데이터베이스 연결 대상이 일치하지 않습니다.",
    }
    message = messages.get(error.args[0], "데이터베이스 호환성을 확인할 수 없습니다.")
    if request.path.startswith("/api/") or request.is_json or request.headers.get("X-Trip-Detail") == "1":
        return jsonify(error=message), 503
    return render_template("error.html", title="데이터베이스 확인 필요", message=message), 503


@app.before_request
def reject_new_special_dates():
    if request.method != "POST":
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


app.add_template_filter(inputs.format_average_score, "average_score")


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


app.add_url_rule("/", view_func=explore.home)
app.add_url_rule("/travel", view_func=explore.travel)


app.add_url_rule("/dashboard", view_func=stats.dashboard_page)


app.add_url_rule('/dashboard/reviews', methods=['GET', 'POST'], view_func=stats.review_visits_018)


@app.after_request
def vary_calendar_results(response):
    if request.endpoint == "calendar_page":
        response.vary.add("X-Calendar-Results")
    return response


app.add_url_rule("/calendar", view_func=explore.calendar_page)
app.add_url_rule("/api/travel/options", view_func=explore.travel_options)


app.add_url_rule("/api/travel/search", view_func=explore.travel_search)

app.add_url_rule('/countries', view_func=masters.countries)
app.add_url_rule('/countries/<int:country_id>/edit/check-name', view_func=masters.check_country_name)
app.add_url_rule('/countries/add/check-name', view_func=masters.check_country_name)
app.add_url_rule('/countries/add', methods=['GET', 'POST'], view_func=masters.add_country)
app.add_url_rule('/countries/<int:country_id>/edit', methods=['GET', 'POST'], view_func=masters.edit_country)
app.add_url_rule('/locations', view_func=masters.locations)
app.add_url_rule('/locations/<int:location_id>/edit/check-name', view_func=masters.check_location_name)
app.add_url_rule('/locations/add/check-name', view_func=masters.check_location_name)
app.add_url_rule('/locations/add', methods=['GET', 'POST'], view_func=masters.add_location)
app.add_url_rule('/locations/<int:location_id>/edit', methods=['GET', 'POST'], view_func=masters.edit_location)


app.add_url_rule('/trips/<int:trip_id>/city-order', methods=["POST"], view_func=visits.save_city_order)
app.add_url_rule('/trips/<int:trip_id>/visits/<kind>/<int:visit_id>/score', methods=["POST"], view_func=visits.score_visit)
app.add_url_rule('/trips/<int:trip_id>/visits/delete', methods=["POST"], view_func=visits.delete_trip_visit)
app.add_url_rule('/trips/<int:trip_id>/urls', methods=["POST"], view_func=visits.update_trip_urls)
app.add_url_rule('/trips/<int:trip_id>', methods=['GET', 'POST'], view_func=visits.trip_detail)
app.add_url_rule('/trips/<int:trip_id>/countries/<int:country_id>/locations', methods=['GET', 'POST'], view_func=visits.trip_locations)
app.add_url_rule('/trips', view_func=trip_pages.trips)
app.add_url_rule('/trips/add', methods=['GET', 'POST'], view_func=trip_pages.add_trip)
app.add_url_rule('/trips/<int:trip_id>/edit', methods=['GET', 'POST'], view_func=trip_pages.edit_trip)
app.add_url_rule('/trips/<int:trip_id>/delete', methods=['POST'], view_func=trip_pages.delete_trip)

if __name__ == "__main__":
    app.run(debug=True)
