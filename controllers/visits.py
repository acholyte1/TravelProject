from flask import abort, jsonify, redirect, render_template, request, url_for

from controllers.inputs import VISIT_LOCK_RETRY_MESSAGE, detail_submission, trip_modal_context
from services import visits


def _error_response(result):
    if "bad_request" in result:
        abort(400)
    if "not_found" in result:
        abort(404)
    if "retry" in result:
        return jsonify(error=VISIT_LOCK_RETRY_MESSAGE), 409
    for key, status in (("missing", 404), ("invalid", 422), ("conflict", 409),
                        ("unavailable", 503), ("failure", 500)):
        if key in result:
            return jsonify(error=result[key]), status
    return None


def save_city_order(trip_id):
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or set(body) != {"version", "groups"}:
        abort(400)
    groups = body["groups"]
    if (not isinstance(body["version"], str) or not isinstance(groups, list) or not groups
            or any(not isinstance(row, list) or any(type(key) is not int for key in row)
                   for row in groups)):
        abort(400)
    result = visits.reorder(trip_id, body)
    return _error_response(result) or jsonify(saved=True)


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
    result = visits.save_score(trip_id, kind, visit_id, action, value, target)
    if "stale" in result:
        abort(409, result["stale"])
    if "retry" in result:
        abort(409, VISIT_LOCK_RETRY_MESSAGE)
    error = _error_response(result)
    if error:
        return error
    if detail_submission():
        return jsonify(saved=True, score=int(value) if action == "save" else None)
    return redirect(url_for("trip_detail", trip_id=trip_id), code=303)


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
    result = visits.delete_visit(trip_id, kind, visit_id, request.form)
    return _error_response(result) or jsonify(deleted=True)


def update_trip_urls(trip_id):
    form = request.form
    if (set(form) != {"urls", "trip_urls_version"} or request.files
            or any(len(form.getlist(k)) != 1 for k in form) or not form["trip_urls_version"]):
        return jsonify(error="링크 목록과 버전을 한 번씩 전달해 주세요."), 422
    result = visits.replace_trip_urls(trip_id, form)
    return _error_response(result) or jsonify(saved=True)


def _visit_response(result, trip_id, destination):
    if "saved" in result:
        return jsonify(saved=True) if detail_submission() else redirect(destination)
    if "invalid_form" in result:
        message = result["invalid_form"]
        return (jsonify(error=message) if detail_submission() else message), 422
    if "conflict" in result and not detail_submission() and result.get("plain"):
        return result["conflict"], 409
    if "pending" in result and "trip" not in result:
        if detail_submission() or request.args.get("modal") == "edit":
            return jsonify(error="중복 후보를 확인해 주세요.", review_candidates=result["pending"]), 409
        return render_template("trips/confirm_review.html", candidates=result["pending"]), 409
    for key in ("change", "score"):
        field = "confirm_" + key
        if field in result:
            if detail_submission():
                return jsonify(result), 409
            return render_template("trips/confirm_score.html", message=result["message"],
                                   trip_id=trip_id, **{key: result[field]}), 409
    return _error_response(result)


def trip_detail(trip_id, *, retry_notice=False):
    result = visits.read_detail(trip_id, request.method == "POST", request.form,
                                detail_submission(), VISIT_LOCK_RETRY_MESSAGE if retry_notice else None,
                                request.method == "GET" and request.args.get("modal") == "detail")
    if "reload" in result:
        return trip_detail(trip_id, retry_notice=True)
    if "modal_trip" in result:
        return render_template("trips/_detail.html", trip=result["modal_trip"], trip_context=trip_modal_context())
    response = _visit_response(result, trip_id, f"/trips/{trip_id}")
    if response:
        return response
    return render_template("trips/detail.html", **result)


def trip_locations(trip_id, country_id, *, retry_notice=False):
    result = visits.read_locations(trip_id, country_id, request.method == "POST", request.form,
                                   detail_submission(), VISIT_LOCK_RETRY_MESSAGE if retry_notice else None)
    if "reload" in result:
        return trip_locations(trip_id, country_id, retry_notice=True)
    response = _visit_response(result, trip_id, f"/trips/{trip_id}/countries/{country_id}/locations")
    if response:
        return response
    return render_template("trips/locations.html", **result)
