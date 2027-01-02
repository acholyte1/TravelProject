import pymysql

import db
from repositories import masters as store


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


def validate_region_id(cursor, raw):
    if raw is None or raw == "":
        return None, None
    error = "등록된 지역을 선택해 주세요."
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 10:
        return raw, error
    region_id = int(raw)
    if not 1 <= region_id <= 2147483647:
        return raw, error
    if store.lock_region(cursor, region_id) is None:
        return raw, error
    return region_id, None


def group_scored_visits(rows):
    trips = {}
    for row in rows:
        trip = trips.setdefault(row["trip_id"], {**row, "visits": []})
        trip["visits"].append(row)
    return list(trips.values())


def list_countries(filters, sort, direction):
    conn = db.get_connection()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            return store.fetch_country_page(cursor, filters, sort, direction)
    finally:
        conn.close()


def list_locations(filters, sort, direction):
    conn = db.get_connection()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            return store.fetch_location_page(cursor, filters, sort, direction)
    finally:
        conn.close()


def check_name(kind, name, name_ko, exclude_id, country_id=None):
    conn = db.get_connection()
    try:
        with conn.cursor() as cursor:
            if kind == "country":
                return store.country_name_exists(cursor, name, name_ko, exclude_id)
            return store.location_name_exists(cursor, country_id, name, name_ko, exclude_id)
    finally:
        conn.close()


def country_form(post, form, args, modal, country_id=None, detail_url=None):
    conn = db.get_connection()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            return save_country(conn, cursor, post, form, args, modal, country_id, detail_url)
    finally:
        conn.close()


def save_country(conn, cursor, post, form, args, modal, country_id, detail_url):
    """조회·저장 및 오류 재표시에 같은 잠금과 커서를 사용한다."""
    error = None
    country = None
    name_ko = form.get("country_name_ko", "").strip() or None
    if country_id is not None:
        # 수정은 기존 행을 읽기 전부터 한글 이름을 보호한다.
        if post and name_ko and not store.lock_country_names(cursor):
            error = "다른 국가를 저장 중입니다. 잠시 후 다시 시도해 주세요."
        country = store.load_country(cursor, country_id)
        if country is None:
            return None
    form_data = country if country is not None else form
    if post:
        name = form["country_name"].strip()
        pick_yn, code = "N", None
        try:
            pick_yn, code = master_018_values(form, country=True)
        except ValueError as exc:
            error = error or str(exc)
        region_id = form.get("region_id") or None
        # 등록은 입력 오류가 없는 경우에만 이름 잠금을 요청한다.
        if country_id is None and error is None and name_ko and not store.lock_country_names(cursor):
            error = "다른 국가를 등록 중입니다. 잠시 후 다시 시도해 주세요."
        if error is None and store.country_name_exists(cursor, name, name_ko, country_id):
            error = "이미 등록된 국가입니다."
        if error is None:
            region_id, error = validate_region_id(cursor, region_id)
        if error is None:
            try:
                target = None
                if country_id is None:
                    store.insert_country(cursor, name, name_ko, region_id, pick_yn, code)
                    if modal:
                        target = detail_url(cursor.lastrowid)
                else:
                    store.update_country(cursor, name, name_ko, region_id, pick_yn, code, country_id)
                conn.commit()
                return {"saved": True, "target": target}
            except pymysql.err.IntegrityError as exc:
                conn.rollback()
                if exc.args[0] != 1062:
                    raise
                error = "이미 등록된 국가입니다."
        if country_id is not None:
            form_data = dict(country_name=name, country_name_ko=name_ko or "",
                             map_code=form.get("map_code", ""), pick_yn=pick_yn, region_id=region_id)
    if country_id is None:
        return dict(regions=store.regions_for_list(cursor), error=error, form_data=form_data)
    country_locations = []
    country_trips = []
    country_tab = "cities"
    return_location = location_origin_country = None
    city_name = ""
    city_page = city_pages = 1
    if modal == "detail":
        return_location = args.get("return_location", type=int)
        location_origin_country = args.get("location_origin_country", type=int)
        if args.get("country_tab") == "trips":
            country_tab = "trips"
        city_name = args.get("city_name", "").strip()
        city_page = max(1, args.get("city_page", 1, type=int))

    if modal == "detail" and not return_location and country_tab == "trips":
        country_trips = group_scored_visits(store.fetch_linked_trips(cursor, "country", country_id))
    elif modal == "detail" and not return_location:
        country_locations, city_page, city_pages = store.fetch_cities(cursor, country_id, city_name, city_page)
    return dict(country=country, country_locations=country_locations, country_trips=country_trips,
                country_tab=country_tab, return_location=return_location,
                location_origin_country=location_origin_country, city_name=city_name,
                city_page=city_page, city_pages=city_pages, regions=store.regions_for_list(cursor),
                error=error, form_data=form_data)


def location_form(post, form, modal, location_id=None, detail_url=None):
    conn = db.get_connection()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            return save_location(conn, cursor, post, form, modal, location_id, detail_url)
    finally:
        conn.close()


def save_location(conn, cursor, post, form, modal, location_id, detail_url):
    error = None
    location = None
    if location_id is not None:
        location = store.load_location(cursor, location_id)
        if location is None:
            return None
    form_data = location if location is not None else form
    if post:
        country_id = form.get("country_id", "").strip()
        location_name = form.get("location_name", "").strip()
        location_name_ko = form.get("location_name_ko", "").strip() or None
        pick_yn = "N"
        try:
            pick_yn, _ = master_018_values(form)
        except ValueError as exc:
            error = error or str(exc)
        region_id = form.get("region_id") or None

        if (
            not country_id.isdigit()
            or not location_name
        ):
            error = "국가, 도시명, 방문 상태를 입력해 주세요."
        elif error is None:
            if store.lock_country(cursor, country_id) is None:
                error = "등록된 국가를 선택해 주세요."
            elif store.location_name_exists(cursor, int(country_id), location_name, location_name_ko,
                                            location_id, lock=True):
                error = "선택한 국가에 이미 등록된 도시입니다."
            if error is None:
                region_id, error = validate_region_id(cursor, region_id)
            if error is None:
                try:
                    target = None
                    if location_id is None:
                        store.insert_location(cursor, country_id, location_name, location_name_ko, region_id, pick_yn)
                        if modal:
                            target = detail_url(cursor.lastrowid)
                    else:
                        store.update_location(cursor, country_id, location_name, location_name_ko,
                                              region_id, pick_yn, location_id)
                    conn.commit()
                    return {"saved": True, "target": target}
                except pymysql.err.IntegrityError as exc:
                    conn.rollback()
                    if exc.args[0] != 1062:
                        raise
                    error = "선택한 국가에 이미 등록된 도시입니다."
        if location_id is not None:
            form_data = {
                "country_id": country_id,
                "location_name": location_name,
                "location_name_ko": location_name_ko or "",
                "pick_yn": pick_yn,
                "region_id": region_id,
            }
    context = dict(countries=store.country_choices(cursor), regions=store.regions_for_list(cursor),
                   error=error, form_data=form_data)
    if location_id is not None:
        trips = []
        if modal == "detail":
            trips = group_scored_visits(store.fetch_linked_trips(cursor, "location", location_id))
        context.update(location=location, location_trips=trips)
    return context
