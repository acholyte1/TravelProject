"""방문 조회 조립, 변경 판정 및 저장 거래."""
import hashlib
import json
import logging
from datetime import date

import pymysql

import db
from repositories import links, locks, trips, visits as store
from repositories import reviews as decisions
from services import reviews
from services.periods import (calculate_stayed_day, outside_country_period,
                              parse_optional_date, visit_period_conflicts)
from trip_urls import parse_trip_urls
from visit_details import digest, parse_details

logger = logging.getLogger(__name__)


def load_trip_urls(cursor, trip_id):
    rows = links.fetch_trip_urls(cursor, trip_id)
    return rows, digest([trip_id, rows])


def load_details(cursor, trip_id, visits, visit_id=None, country_id=None):
    if not visits:
        return
    by_id = {v["trip_location_id"]: v for v in visits}
    for visit in visits:
        visit["urls"] = []
    for row in links.fetch_visit_urls(cursor, trip_id, visit_id, country_id):
        if isinstance(row["visit_date"], date):
            row["visit_date"] = row["visit_date"].isoformat()
        by_id[row["trip_location_id"]]["urls"].append(row)
    for visit in visits:
        snapshot = [visit.get(k) for k in ("trip_location_id", "location_id", "location_in",
                                            "location_out", "sort_order", "memo", "urls")]
        visit["version"] = digest(snapshot)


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


def has_visit_period_conflict(cursor, kind, trip_id, target_id, start, end, exclude_id=None):
    if start is None or end is None:
        return False
    return any(
        visit_period_conflicts(start, end, row["period_start"], row["period_end"])
        for row in store.list_periods(cursor, kind, trip_id, target_id, exclude_id)
    )


def country_delete_block(cursor, trip_id, visit_id):
    visits = store.lock_country_visits(cursor, trip_id)
    target = next((v for v in visits if v["trip_country_id"] == visit_id), None)
    if target is None:
        return "삭제할 국가 방문 기록을 찾을 수 없습니다.", 404
    country_id = target["country_id"]
    children = store.lock_child_visits(cursor, trip_id, country_id)
    pending = group_trip_cities(visits, children)
    blockers = target["cities"] or pending.get(country_id)
    if not blockers:
        return None
    city = store.get_city_name(cursor, blockers[0]["location_id"])
    name = city["name"] if city else "이름 미확인"
    if target["cities"]:
        return f"이 회차에 방문 도시({name})가 있어 삭제할 수 없습니다.", 409
    return f"방문 회차가 미확정인 도시({name})가 있습니다. 방문 일정을 먼저 확인해 주세요.", 409


def visit_conflict(conn):
    conn.rollback()
    message = "방문 정보가 변경되었습니다. 새로고침 후 다시 시도해 주세요."
    return {"conflict": message, "plain": True}


def confirm_city_change(form, conn, visit, target, trip_id):
    discard = form.get("discard_draft") == "1"
    token = digest([visit["version"], visit["score"], target, discard])
    if "confirmed_change" in form:
        if form.getlist("confirmed_change") == [token]:
            return None
        return visit_conflict(conn)
    if not discard and not visit["memo"] and not visit["urls"]:
        if "visit_version" not in form:
            return confirm_score_removal(form, conn, visit, target, "도시", trip_id)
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
    return dict(confirm_change=token, message=message)


def confirm_score_removal(form, conn, visit, target_id, label, trip_id):
    if not visit.get("score") or visit["target_id"] == target_id:
        return None
    if form.getlist("confirmed_score") == [str(visit["score"])]:
        return None
    conn.rollback()
    message = f"방문 {label}를 변경하면 기존 평가({visit['score']}점)가 삭제되며 복구할 수 없습니다. 변경하시겠습니까?"
    return dict(confirm_score=visit["score"], message=message)


def visit_purpose_input(form, original=None):
    from purpose_018 import purpose
    return purpose(form.get("visit_purpose", (original or {}).get("visit_purpose")), nullable=True)


def reorder(trip_id, body):
    groups = body["groups"]
    with db.get_connection() as conn, conn.cursor(pymysql.cursors.DictCursor) as cursor:
        try:
            # All visit writers lock the parent before their first snapshot read.
            if trips.lock_visit_trip(cursor, trip_id) is None:
                return {"not_found": True}
            visits, cities = store.load_timeline(cursor, trip_id)
            pending = group_trip_cities(visits, cities)
            version, current = timeline_order(visits, cities, pending)
            if version != body["version"]:
                return {"conflict": "방문 기록이 변경되었습니다. 새로고침 후 다시 편집해 주세요."}
            if len(groups) != len(current) or any(
                sorted(new) != sorted(old) for new, old in zip(groups, current)
            ):
                return {"bad_request": True}
            changes = [(rank, trip_id, key) for new, old in zip(groups, current) if new != old
                       for rank, key in enumerate(new, 1)]
            if changes:
                store.update_order(cursor, changes)
            conn.commit()
        except pymysql.err.OperationalError as exc:
            db.invalidate_on_error(exc)
            conn.rollback()
            if exc.args[0] not in (1205, 1213):
                raise
            return {"retry": True}
    return {"saved": True}


def save_score(trip_id, kind, visit_id, action, value, target):
    with db.get_connection() as conn, conn.cursor() as cursor:
        try:
            if not trips.lock_visit_trip(cursor, trip_id):
                return {"not_found": True}
            row = store.lock_visit(cursor, kind, visit_id, trip_id)
            if not row:
                return {"not_found": True}
            if row[0] != int(target):
                return {"stale": "방문 대상이 변경되었습니다. 새로고침해 주세요."}
            if action=="save":
                purpose = store.get_purpose(cursor, kind, visit_id)
                if purpose == "PICK":
                    return {"invalid": "방문 희망에는 평점을 등록할 수 없습니다."}
            store.write_score(cursor, kind, visit_id, action, value)
            conn.commit()
        except pymysql.OperationalError as exc:
            db.invalidate_on_error(exc)
            conn.rollback()
            if exc.args[0] in (1205, 1213):
                return {"retry": True}
            raise
    return {"saved": True}


def delete_visit(trip_id, kind, visit_id, form):
    conn = None
    try:
        conn = db.get_connection()
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            locks.begin_018_write(cursor)
            if trips.lock_visit_trip(cursor, trip_id) is None:
                conn.rollback()
                return {"missing": "여행을 찾을 수 없습니다."}
            dest = store.get_destination(cursor, kind, visit_id, trip_id)
            if dest:
                locks.lock_018_destinations(cursor,kind,[dest["target"]])
            rating = store.get_score(cursor, kind, trip_id, visit_id)
            if rating and form.getlist("confirmed_score") != [str(rating["score"])]:
                conn.rollback()
                return {"conflict": "평가가 변경되었습니다. 새로고침 후 다시 삭제해 주세요."}
            if kind == "location":
                visit = store.get_city_for_delete(cursor, trip_id, visit_id)
                if visit:
                    load_details(cursor, trip_id, [visit], visit_id)
                    if (visit["memo"] or visit["urls"] or "visit_version" in form) and (
                            form.getlist("visit_version") != [visit["version"]]):
                        return visit_conflict(conn)
                    if "visit_version" in form and not rating and "confirmed_score" in form:
                        return visit_conflict(conn)
            if kind == "country":
                block = country_delete_block(cursor, trip_id, visit_id)
                if block:
                    conn.rollback()
                    return {"missing" if block[1] == 404 else "conflict": block[0]}
            if store.delete_visit(cursor, kind, visit_id, trip_id) != 1:
                conn.rollback()
                return {"missing": "방문 기록을 찾을 수 없거나 이미 삭제되었습니다."}
        conn.commit()
        return {"deleted": True}
    except pymysql.MySQLError as exc:
        db.invalidate_on_error(exc)
        if conn:
            try:
                conn.rollback()
            except pymysql.MySQLError as db_error:
                db.invalidate_on_error(db_error)
                logger.exception("Visit deletion rollback failed")
                return {"failure": "연결 오류로 삭제 결과를 확인하지 못했습니다. 새로고침해 주세요."}
        code = exc.args[0] if exc.args else None
        if code in (1205, 1213):
            return {"retry": True}
        if code == 1451:
            return {"conflict": "다른 데이터가 이 방문 기록을 참조하고 있어 삭제할 수 없습니다."}
        logger.exception("Visit deletion failed")
        return {"failure": "삭제 결과를 확인하지 못했습니다. 새로고침 후 확인해 주세요."}
    finally:
        if conn:
            conn.close()


def replace_trip_urls(trip_id, form):
    conn = db.get_connection()
    try:
        # Discard any snapshot from connection setup. All URL writers serialize
        # on the parent; the first consistent read must follow that lock.
        conn.rollback()
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            if not trips.lock_trip(cursor, trip_id):
                conn.rollback()
                return {"not_found": True}
            # A child range lock can deadlock inserts for unrelated trips in the same gap.
            existing, version = load_trip_urls(cursor, trip_id)
            if form["trip_urls_version"] != version:
                conn.rollback()
                return {"conflict": "여행 링크가 변경되었습니다. 새로고침 후 다시 시도해 주세요."}
            try:
                rows = parse_trip_urls(form["urls"], existing)
            except ValueError as exc:
                conn.rollback()
                return {"invalid": str(exc)}
            links.save_trip_urls(cursor, trip_id, existing, rows)
        conn.commit()
        return {"saved": True}
    except pymysql.MySQLError as exc:
        db.invalidate_on_error(exc)
        conn.rollback()
        if exc.args[0] in (1205, 1213):
            return {"retry": True}
        if exc.args[0] == 1146:
            return {"unavailable": "여행 링크 기능을 사용할 수 없습니다."}
        raise
    finally:
        conn.close()


def save_country_visit(conn, cursor, trip_id, form, action, editing_trip_country_id, detail):
    error = None
    country_id = form.get("country_id", "").strip()
    in_date_value = form.get("in_date", "").strip()
    out_date_value = form.get("out_date", "").strip()
    in_date, in_date_valid = parse_optional_date(in_date_value)
    out_date, out_date_valid = parse_optional_date(out_date_value)

    if action == "edit":
        trip_country_id = form.get("trip_country_id", "").strip()
        if not trip_country_id.isdigit():
            return {"not_found": True}
        editing_trip_country_id = int(trip_country_id)
        original_visit = store.get_country_visit(cursor, editing_trip_country_id, trip_id)
        if original_visit is None:
            return {"not_found": True}
    elif action != "add":
        return {"bad_request": True}

    try:
        override = visit_purpose_input(form, original_visit if action == "edit" else None)
    except ValueError as exc:
        return {"invalid": str(exc)}

    if not country_id.isdigit():
        error = "국가를 선택해 주세요."
    elif not in_date_valid or not out_date_valid:
        error = "올바른 시작일과 종료일을 입력해 주세요."
    elif in_date is not None and out_date is not None and in_date > out_date:
        error = "시작일은 종료일보다 늦을 수 없습니다."
    else:
        country = store.find_country(cursor, country_id)
        if country is None:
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
                targets=[int(country_id)]
                if action=="edit": targets.append(original_visit["target_id"])
                locks.lock_018_destinations(cursor,"country",targets)
                if action=="edit":
                    children = store.child_periods(cursor, editing_trip_country_id)
                    changed = (original_visit["in_date"], original_visit["out_date"]) != (in_date, out_date)
                    if changed and any(outside_country_period(
                            in_date, out_date, child["location_in"], child["location_out"])
                            for child in children):
                        conn.rollback()
                        message = "새 국가 방문 기간을 벗어나는 도시 일정이 있습니다. 도시 날짜나 방문 회차를 먼저 수정해 주세요."
                        return {"invalid_form": message}
                    locks.lock_018_destinations(cursor,"location",[r["target"] for r in children])
                if action == "add":
                    editing_trip_country_id = store.insert_country_visit(cursor, trip_id, country_id, in_date, out_date, stayed_day)
                else:
                    confirmation = confirm_score_removal(form,
                        conn, original_visit, int(country_id), "국가", trip_id,
                    )
                    if confirmation:
                        return confirmation
                    if (original_visit["target_id"] != int(country_id) or original_visit["visit_purpose"] != override):

                        decisions.invalidate_review(cursor, "country", editing_trip_country_id)
                        child_visits = store.child_ids(cursor, editing_trip_country_id)
                        for child in child_visits:
                            affected_children.add(child["trip_location_id"])
                            decisions.invalidate_review(cursor,"location",child["trip_location_id"])
                    elif (original_visit["in_date"],original_visit["out_date"])!=(in_date,out_date):

                        decisions.reconsider_review(cursor,"country",editing_trip_country_id)
                    store.update_country_visit(cursor, editing_trip_country_id, trip_id, country_id, in_date, out_date, stayed_day)
                store.set_country_purpose(cursor, override, editing_trip_country_id)
                review = reviews.check_018_reviews(cursor, form.get("review_choices", "{}"), "country",
                                                   editing_trip_country_id, affected_children)
                if review:
                    conn.rollback()
                    return review
                conn.commit()
                return {"saved": True}
            except pymysql.err.IntegrityError as exc:
                conn.rollback()
                if exc.args[0] in (1451,1452):
                    return {"conflict": "연결된 도시의 국가 귀속을 먼저 변경해 주세요."}
                if exc.args[0] != 1062:
                    raise
                error = "이 여행에 같은 국가와 날짜의 방문 기록이 이미 있습니다."
    return {"redisplay": error, "editing": editing_trip_country_id}


def read_detail(trip_id, post, form, detail, retry_message, modal):
    conn = db.get_connection()
    saving = post and not retry_message
    action = form.get("action") if post else None
    error = retry_message
    add_form_data = form if action == "add" else {}
    edit_form_data = form if action == "edit" else {}
    editing_trip_country_id = edit_form_data.get("trip_country_id", type=int) if edit_form_data else None
    lock_failed = False

    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            if saving:
                locks.begin_018_write(cursor)
            # On save the parent lock must precede the first consistent read.
            trip = trips.get_trip(cursor, trip_id, lock=saving)

            if trip is None:
                return {"not_found": True}

            if modal:
                return {"modal_trip": trip}
            if saving:
                outcome = save_country_visit(conn, cursor, trip_id, form, action,
                                      editing_trip_country_id, detail)
                if "redisplay" not in outcome:
                    return outcome
                error = outcome["redisplay"]
                editing_trip_country_id = outcome["editing"]
            if error and detail:
                return {"invalid": error}

            countries = store.list_countries(cursor)
            trip_countries, cities = store.load_timeline(cursor, trip_id)
            options = store.list_options(cursor, trip_id)
            load_details(cursor, trip_id, cities)
            try:
                trip_urls, trip_urls_version = load_trip_urls(cursor, trip_id)
            except pymysql.ProgrammingError as exc:
                db.invalidate_on_error(exc)
                if exc.args[0] != 1146:
                    raise
                # Keep existing details available during a staggered 019 rollout.
                trip_urls, trip_urls_version = None, None
    except pymysql.err.OperationalError as exc:
        db.invalidate_on_error(exc)
        if not saving or exc.args[0] not in (1213, 1205):
            raise
        conn.rollback()
        lock_failed = True
    finally:
        conn.close()

    if lock_failed:
        return {"reload": True}

    pending = group_trip_cities(trip_countries, cities)
    order_version, order_groups = timeline_order(trip_countries, cities, pending)
    # Classify before separating warnings so deletion and card counts agree.
    mismatches = [city for city in cities if city.get("mismatch")]
    return dict(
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


def save_city_visit(conn, cursor, trip_id, country_id, form, action, editing_trip_location_id, detail, parent_options):
    error = None
    location_id = form.get("location_id", "").strip()
    location_in_value = form.get("location_in", "").strip()
    location_out_value = form.get("location_out", "").strip()
    location_in, location_in_valid = parse_optional_date(location_in_value)
    location_out, location_out_valid = parse_optional_date(location_out_value)

    if action == "edit":
        trip_location_id = form.get("trip_location_id", "").strip()
        if not trip_location_id.isdigit():
            return {"not_found": True}
        editing_trip_location_id = int(trip_location_id)
        original_visit = store.get_city_visit(cursor, editing_trip_location_id, trip_id, country_id)
        if original_visit is None:
            return {"not_found": True}
        load_details(cursor, trip_id, [original_visit], editing_trip_location_id)
        if any(k in form for k in ("visit_version", "memo", "urls")) and (
                form.getlist("visit_version") != [original_visit["version"]]):
            return visit_conflict(conn)
    elif action != "add":
        return {"bad_request": True}

    from purpose_018 import classify_parent
    try:
        override = visit_purpose_input(form, original_visit if action == "edit" else None)
        if "trip_country_id" in form:
            raw = form.get("trip_country_id")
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
        return {"invalid": str(exc)}

    existing = original_visit["urls"] if action == "edit" else []
    write_memo = "memo" in form
    try:
        memo, urls = parse_details(form, existing, location_in, location_out)
    except ValueError as exc:
        conn.rollback()
        return {"invalid_form": str(exc)}

    if not location_id.isdigit():
        error = "도시를 선택해 주세요."
    elif not location_in_valid or not location_out_valid:
        error = "올바른 도시 도착일과 출발일을 입력해 주세요."
    elif location_in is not None and location_out is not None and location_in > location_out:
        error = "도시 도착일은 출발일보다 늦을 수 없습니다."
    elif parent and outside_country_period(
            parent["start"], parent["end"], location_in, location_out):
        error = "도시 도착일과 출발일은 선택한 국가 방문 기간 안에서 입력해 주세요."
    else:
        city = store.find_location(cursor, location_id, country_id)
        if city is None:
            error = "선택한 국가에 등록된 도시를 선택해 주세요."
        elif has_visit_period_conflict(
            cursor, "location", trip_id, int(location_id), location_in, location_out,
            editing_trip_location_id,
        ):
            error = "이 여행에 같은 도시의 중복되거나 겹치는 방문 기간이 있습니다."
        else:
            stayed_day = calculate_stayed_day(location_in, location_out)
            targets=[int(location_id)]
            if action=="edit": targets.append(original_visit["location_id"])
            locks.lock_018_destinations(cursor,"country",[country_id])
            locks.lock_018_destinations(cursor,"location",targets)
            if action == "add":
                editing_trip_location_id = store.insert_city_visit(cursor, trip_id, country_id, location_id, location_in, location_out, stayed_day)
            else:
                if original_visit["location_id"] != int(location_id):
                    write_memo = True
                    confirmation = confirm_city_change(form, conn, original_visit, int(location_id), trip_id)
                    if confirmation:
                        return confirmation
                    memo, urls = None, []
                elif "confirmed_change" in form:
                    return visit_conflict(conn)
                if (original_visit["location_id"] != int(location_id) or original_visit["trip_country_id"] != parent_id or original_visit["visit_purpose"] != override):

                    decisions.invalidate_review(cursor,"location",editing_trip_location_id)
                elif (original_visit["location_in"],original_visit["location_out"])!=(location_in,location_out):

                    decisions.reconsider_review(cursor,"location",editing_trip_location_id)
                store.update_city_visit(cursor, editing_trip_location_id, trip_id, country_id, location_id, location_in, location_out, stayed_day)
            store.set_city_parent(cursor, parent_id, override, editing_trip_location_id)
            review = reviews.check_018_reviews(cursor, form.get("review_choices", "{}"), "location",
                                               editing_trip_location_id)
            if review:
                conn.rollback()
                return review
            if write_memo:
                store.update_memo(cursor, memo, editing_trip_location_id)
            links.save_urls(cursor, editing_trip_location_id, existing, urls)
            conn.commit()
            return {"saved": True}
    return {"redisplay": error, "editing": editing_trip_location_id}


def read_locations(trip_id, country_id, post, form, detail, retry_message):
    conn = db.get_connection()
    saving = post and not retry_message
    action = form.get("action") if post else None
    error = retry_message
    add_form_data = form if action == "add" else {}
    edit_form_data = form if action == "edit" else {}
    editing_trip_location_id = edit_form_data.get("trip_location_id", type=int) if edit_form_data else None
    lock_failed = False

    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            if saving:
                locks.begin_018_write(cursor)
                # Use the same parent lock as country saves before any consistent read.
                if trips.lock_visit_trip(cursor, trip_id) is None:
                    return {"not_found": True}
            trip_country = store.get_trip_country(cursor, trip_id, country_id)

            if trip_country is None:
                return {"not_found": True}

            parent_options = store.list_parents(cursor, trip_id, country_id)
            if saving:
                outcome = save_city_visit(conn, cursor, trip_id, country_id, form, action,
                                      editing_trip_location_id, detail, parent_options)
                if "redisplay" not in outcome:
                    return outcome
                error = outcome["redisplay"]
                editing_trip_location_id = outcome["editing"]
            if error and detail:
                return {"invalid": error}

            locations = store.list_locations(cursor, country_id)

            visited_locations = store.visited_locations(cursor, trip_id, country_id)
            if visited_locations:
                load_details(cursor, trip_id, visited_locations, country_id=country_id)
    except pymysql.MySQLError as exc:
        db.invalidate_on_error(exc)
        conn.rollback()
        if not saving or exc.args[0] not in (1213, 1205):
            raise
        lock_failed = True
    finally:
        conn.close()

    if lock_failed:
        return {"reload": True}

    return dict(
        trip_country=trip_country,
        parent_options=parent_options,
        locations=locations,
        trip_locations=visited_locations,
        error=error,
        add_form_data=add_form_data,
        edit_form_data=edit_form_data,
        editing_trip_location_id=editing_trip_location_id,
    )
