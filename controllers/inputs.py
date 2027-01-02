from decimal import Decimal, ROUND_HALF_UP

from flask import request


def format_average_score(value):
    if not isinstance(value, (Decimal, int, float)):
        return "-"
    return str(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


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
