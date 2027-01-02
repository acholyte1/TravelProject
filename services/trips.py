import pymysql

import db
from repositories import locks, reviews as decisions, trips as store
from services import reviews
from services.periods import parse_date, calculate_stayed_day


def list_trips(filters, sort, direction):
    in_date = parse_date(filters["in_date"])
    out_date = parse_date(filters["out_date"])
    period_start = parse_date(filters["period_start"])
    period_end = parse_date(filters["period_end"])
    conn = db.get_connection()

    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            return store.fetch_trips(cursor, filters, sort, direction, in_date, out_date, period_start, period_end)
    finally:
        conn.close()


def calendar_visibility(form):
    values = form.getlist("calendar_visible_yn")
    if not values:
        return "N"  # Unchecked checkbox
    return values[0] if len(values) == 1 and values[0] in ("Y", "N") else None


def create_trip(form, detail_url):
    trip_name = form.get("trip_name", "").strip()
    trip_memo = form.get("trip_memo", "").strip() or None
    in_date = parse_date(form.get("in_date", "").strip())
    out_date = parse_date(form.get("out_date", "").strip())

    trip_type = form.get("trip_type", "TRIP")
    from purpose_018 import purpose
    try:
        purpose(trip_type)
    except ValueError as exc:
        return {"invalid": str(exc)}
    if any(form.get(k, "").strip() and v is None for k,v in (("in_date",in_date),("out_date",out_date))):
        return {"invalid": "올바른 날짜를 입력해 주세요."}
    visibility = calendar_visibility(form)
    if visibility is None:
        error = "만년달력 표시 값은 Y 또는 N이어야 합니다."
    elif not trip_name:
        error = "여행 이름을 입력해 주세요."
    elif len(trip_name) > 100:
        error = "여행 이름은 100자 이하로 입력해 주세요."
    elif (in_date is None or out_date is None) and (trip_type in ("TRIP","WORK")):
        error = "시작일과 종료일을 입력해 주세요."
    elif in_date is not None and out_date is not None and in_date > out_date:
        error = "시작일은 종료일보다 늦을 수 없습니다."
    else:
        stayed_day = calculate_stayed_day(in_date, out_date)
        conn = db.get_connection()
        try:
            with conn.cursor() as cursor:
                store.insert_trip(cursor, trip_name, trip_memo, in_date, out_date, stayed_day, visibility, trip_type)
                target = detail_url(cursor.lastrowid) if detail_url else None
            conn.commit()
        finally:
            conn.close()
        return {"saved": True, "target": target}
    return {"error": error}


def edit_trip(trip_id, post, form):
    conn = db.get_connection()
    error = None
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            if post:
                locks.begin_018_write(cursor)
            trip = store.get_trip(cursor, trip_id, lock=post)
            if trip is None:
                return None
            if post:
                trip_name = form.get("trip_name", "").strip()
                trip_memo = form.get("trip_memo", "").strip() or None
                in_date_value = form.get("in_date", "").strip()
                out_date_value = form.get("out_date", "").strip()
                in_date = parse_date(in_date_value)
                out_date = parse_date(out_date_value)

                trip_type = form.get("trip_type", trip.get("trip_type","TRIP"))
                from purpose_018 import purpose
                try:
                    purpose(trip_type)
                except ValueError as exc:
                    return {"invalid": str(exc)}
                if any(form.get(k, "").strip() and v is None for k,v in (("in_date",in_date),("out_date",out_date))):
                    return {"invalid": "올바른 날짜를 입력해 주세요."}
                visibility = calendar_visibility(form)
                if visibility is None:
                    error = "만년달력 표시 값은 Y 또는 N이어야 합니다."
                elif not trip_name:
                    error = "여행 이름을 입력해 주세요."
                elif len(trip_name) > 100:
                    error = "여행 이름은 100자 이하로 입력해 주세요."
                elif (in_date is None or out_date is None) and (trip_type in ("TRIP","WORK")):
                    error = "시작일과 종료일을 입력해 주세요."
                elif in_date is not None and out_date is not None and in_date > out_date:
                    error = "시작일은 종료일보다 늦을 수 없습니다."
                else:
                    stayed_day = calculate_stayed_day(in_date,out_date)
                    type_changed=trip.get("trip_type")!=trip_type
                    dates_changed=(trip["in_date"],trip["out_date"])!=(in_date,out_date)
                    if type_changed or dates_changed:
                        locks.lock_018_trip_destinations(cursor,trip_id)
                    if type_changed:
                        decisions.invalidate_trip_reviews(cursor,trip_id)
                    elif dates_changed:
                        decisions.reconsider_trip_reviews(cursor,trip_id)
                    store.update_trip(cursor, trip_name, trip_memo, in_date, out_date,
                                      stayed_day, visibility, trip_type, trip_id)
                    if type_changed or dates_changed:
                        review = reviews.check_018_reviews(cursor, form.get("review_choices", "{}"), "trip", trip_id)
                        if review:
                            conn.rollback()
                            return review
                    conn.commit()
                    return {"saved": True}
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
    return dict(trip=trip, error=error, form_data=form_data)


def delete_trip(trip_id):
    conn = db.get_connection()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            locks.begin_018_write(cursor)
            if store.lock_trip(cursor, trip_id):
                locks.lock_018_trip_destinations(cursor, trip_id)
                decisions.invalidate_trip_reviews(cursor, trip_id)
        with conn.cursor() as cursor:
            store.mark_deleted(cursor, trip_id)
        conn.commit()
    finally:
        conn.close()
