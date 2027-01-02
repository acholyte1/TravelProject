from flask import abort, jsonify, redirect, render_template, request, url_for

from services import masters


def countries():
    sort = request.args.get("sort", "id")
    direction = request.args.get("direction", "desc")
    filters = {
        "country_id": request.args.get("country_id", "").strip(),
        "country_name": request.args.get("country_name", "").strip(),
        "visit_status": request.args.get("visit_status", "").strip(),
        "visit_count": request.args.get("visit_count", "").strip(),
        "region_id": request.args.get("region_id", "").strip(),
    }
    countries, regions, sort, direction = masters.list_countries(filters, sort, direction)
    return render_template(
        "countries/list.html",
        countries=countries,
        regions=regions,
        filters=filters,
        sort=sort,
        direction=direction,
    )


def locations():
    sort = request.args.get("sort", "id")
    direction = request.args.get("direction", "desc")
    filters = {
        "location_id": request.args.get("location_id", "").strip(),
        "country_id": request.args.get("country_id", "").strip(),
        "location_name": request.args.get("location_name", "").strip(),
        "visit_status": request.args.get("visit_status", "").strip(),
        "visit_count": request.args.get("visit_count", "").strip(),
        "region_id": request.args.get("region_id", "").strip(),
    }
    locations, countries, regions, sort, direction = masters.list_locations(filters, sort, direction)
    return render_template(
        "locations/list.html",
        locations=locations,
        countries=countries,
        regions=regions,
        filters=filters,
        sort=sort,
        direction=direction,
    )


def check_country_name(country_id=None):
    name = request.args.get("name", "").strip() or None
    name_ko = request.args.get("name_ko", "").strip() or None
    if not (name or name_ko):
        return jsonify(duplicate=False)
    return jsonify(duplicate=masters.check_name("country", name, name_ko, country_id))


def check_location_name(location_id=None):
    country_id = request.args.get("country_id", type=int)
    name = request.args.get("name", "").strip() or None
    name_ko = request.args.get("name_ko", "").strip() or None
    if not country_id or country_id < 1 or not (name or name_ko):
        return jsonify(duplicate=False)
    return jsonify(duplicate=masters.check_name("location", name, name_ko, location_id, country_id))


def add_country():
    modal = "add" if request.args.get("modal") == "add" else None

    def detail_url(ident):
        return url_for("edit_country", country_id=ident, modal="detail")

    result = masters.country_form(request.method == "POST", request.form, request.args, modal, detail_url=detail_url)
    if result.get("saved"):
        return redirect(result["target"], code=303) if modal else redirect("/countries")
    return render_template("countries/_form.html" if modal else "countries/add.html",
                           adding=True, modal=modal, **result)


def add_location():
    modal = "add" if request.args.get("modal") == "add" else None

    def detail_url(ident):
        return url_for("edit_location", location_id=ident, modal="detail")

    result = masters.location_form(request.method == "POST", request.form, modal, detail_url=detail_url)
    if result.get("saved"):
        return redirect(result["target"], code=303) if modal else redirect("/locations")
    return render_template("locations/_form.html" if modal else "locations/add.html",
                           adding=True, modal=modal, **result)


def edit_country(country_id):
    modal = request.args.get("modal")
    result = masters.country_form(request.method == "POST", request.form, request.args, modal, country_id)
    if result is None:
        abort(404)
    if result.get("saved"):
        if modal == "edit":
            return redirect(
                url_for("edit_country", country_id=country_id, modal="detail"),
                code=303,
            )
        return redirect("/countries")
    template = {
        "detail": "countries/_detail.html",
        "edit": "countries/_form.html",
    }.get(modal, "countries/edit.html")
    return render_template(template, modal=modal, **result)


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
    result = masters.location_form(request.method == "POST", request.form, modal, location_id)
    if result is None:
        abort(404)
    if result.get("saved"):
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
    return render_template(templates.get(modal, "locations/edit.html"), modal=modal,
                           from_country=from_country, country_list_state=country_list_state, **result)
