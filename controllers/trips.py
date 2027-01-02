from flask import abort, jsonify, redirect, render_template, request, url_for

from controllers.inputs import detail_submission, trip_modal_context
from services import trips as service


def trips():
    sort = request.args.get("sort", "id")
    direction = request.args.get("direction", "desc")
    filters = {
        "trip_name": request.args.get("trip_name", "").strip(),
        "in_date": request.args.get("in_date", "").strip(),
        "out_date": request.args.get("out_date", "").strip(),
        "period_start": request.args.get("period_start", "").strip(),
        "period_end": request.args.get("period_end", "").strip(),
    }
    trips, sort, direction = service.list_trips(filters, sort, direction)
    return render_template(
        "trips/list.html",
        trips=trips,
        filters=filters,
        sort=sort,
        direction=direction,
    )


def add_trip():
    modal = "add" if request.args.get("modal") == "add" else None
    error = None

    if request.method == "POST":
        def detail_url(ident):
            return url_for("trip_detail", trip_id=ident, modal="detail")

        result = service.create_trip(request.form, detail_url if modal else None)
        if "invalid" in result:
            return jsonify(error=result["invalid"]), 422
        if result.get("saved"):
            return redirect(result["target"], code=303) if modal else redirect("/trips")
        error = result["error"]
    return render_template(
        "trips/_form.html" if modal else "trips/add.html",
        error=error,
        form_data=request.form,
        adding=True,
        modal=modal,
    )


def edit_trip(trip_id):
    modal = "edit" if request.args.get("modal") == "edit" else None
    trip_context = trip_modal_context() if modal else {}
    result = service.edit_trip(trip_id, request.method == "POST", request.form)
    if result is None:
        abort(404)
    if "invalid" in result:
        return jsonify(error=result["invalid"]), 422
    if "pending" in result:
        if detail_submission() or modal:
            return jsonify(error="중복 후보를 확인해 주세요.", review_candidates=result["pending"]), 409
        return render_template("trips/confirm_review.html", candidates=result["pending"]), 409
    if result.get("saved"):
        if detail_submission():
            return jsonify(saved=True)
        if modal:
            return redirect(
                url_for("trip_detail", trip_id=trip_id, modal="detail", **trip_context),
                code=303,
            )
        return redirect("/trips")
    if result["error"] and detail_submission():
        return jsonify(error=result["error"]), 422
    return render_template("trips/_form.html" if modal else "trips/edit.html",
                           trip_context=trip_context, modal=modal, **result)


def delete_trip(trip_id):
    service.delete_trip(trip_id)
    if request.args.get("modal") == "delete":
        return "", 204
    return redirect("/trips")
