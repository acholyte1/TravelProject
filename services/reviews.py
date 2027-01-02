import json

import pymysql

import db
import review_018
from purpose_018 import TRAVEL, REVIEW_STATES, UNREVIEWED, DUPLICATE, periods_may_overlap
from repositories import locks, stats, reviews as store


def load_reviews(cursor):
    data=stats.load_dashboard(cursor)
    trips,rows,candidates=review_018.prepare_reviews(data)
    labels={"country":{r["id"]:r["name"] for r in data["countries"]},
            "location":{r["id"]:r["name"] for r in data["cities"]}}
    for review in candidates:
        review["name"]=labels[review["kind"]].get(review["id"],str(review["id"]))
        review["life_name"]=trips[review["life_trip_id"]]["name"]
        review["ordinary_name"]=trips[review["ordinary_trip_id"]]["name"]
    return trips,rows,candidates


def save_review(cursor, kind, life_id, ordinary_id, state, rows):
    if kind not in ("country","location") or state not in REVIEW_STATES|{"clear"}:
        raise ValueError("중복 검토 정보가 올바르지 않습니다.")
    if state=="clear":
        store.delete_decision(cursor, kind, life_id, ordinary_id)
        return
    visits={r["visit_id"]:r for r in rows[kind]}
    life,ordinary=visits.get(life_id),visits.get(ordinary_id)
    if not life or not ordinary or life["purpose"]!="LIFE" or ordinary["purpose"] not in TRAVEL or life["trip_id"]==ordinary["trip_id"] or (
        life["country_id"],life["id"])!=(ordinary["country_id"],ordinary["id"]):
        raise ValueError("같은 여행지의 LIFE 방문과 독립적인 일반/출장 방문을 연결해야 합니다.")
    if state==DUPLICATE and not periods_may_overlap(life["candidate_period"],ordinary["candidate_period"]):
        raise ValueError("기간이 명확하게 겹치지 않는 기록은 중복 확정할 수 없습니다.")
    store.upsert_decision(cursor, kind, life_id, ordinary_id, state, life, ordinary)


def verify_new_reviews(cursor, kind, visit_id, choices):
    """After tentative insert/update, return pending candidates for confirmation.

    A retry identifies the existing counterpart rather than the tentative
    auto-increment ID of the rolled-back insert. No candidate is auto-excluded.
    """
    def matches(c):
        return c["kind"]==kind and visit_id in (c["life_id"],c["ordinary_id"])
    def key(c):
        return str(c["ordinary_id"] if c["life_id"]==visit_id else c["life_id"])
    return verify_reviews(cursor,matches,key,choices)


def verify_trip_reviews(cursor,trip_id,choices):
    """Stable pair keys distinguish all country/location siblings on trip edit."""
    return verify_reviews(cursor,lambda c:trip_id in (c["life_trip_id"],c["ordinary_trip_id"]),
                          lambda c:f'{c["kind"]}:{c["life_id"]}:{c["ordinary_id"]}',choices)


def verify_country_and_children(cursor,visit_id,child_ids,choices):
    return verify_reviews(cursor,lambda c:(c["kind"]=="country" and visit_id in (c["life_id"],c["ordinary_id"])) or
                           (c["kind"]=="location" and (c["life_id"] in child_ids or c["ordinary_id"] in child_ids)),
                          # Existing single-country save supports the counterpart key;
                          # child-bearing edits use kind+pair keys for ALL rows.
                          lambda c:f'{c["kind"]}:{c["life_id"]}:{c["ordinary_id"]}',choices)


def verify_reviews(cursor,matches,key,choices):
    _,rows,candidates=load_reviews(cursor)
    pending=[]
    for c in candidates:
        if c["state"]!=UNREVIEWED or not matches(c):
            continue
        ident=key(c)
        value=choices.get(ident)
        allowed={"confirmed_independent",DUPLICATE} if c["can_duplicate"] else {"confirmed_independent"}
        if isinstance(value,str) and value in allowed:
            save_review(cursor,c["kind"],c["life_id"],c["ordinary_id"],value,rows)
        else:
            pending.append(dict(other_id=ident,name=c["name"],life_name=c["life_name"],ordinary_name=c["ordinary_name"],priority=c["priority"],can_duplicate=c["can_duplicate"],duplicate_years=c["duplicate_years"]))
    return pending


def list_candidates():
    conn = db.get_connection()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            return load_reviews(cursor)[2]
    finally:
        conn.close()


def decide(form):
    conn = db.get_connection()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            locks.begin_018_write(cursor)
            try:
                kind = form.get("kind")
                a = form.get("life_visit_id", type=int)
                b = form.get("ordinary_visit_id", type=int)
                if kind not in ("country", "location") or not a or not b or a <= 0 or b <= 0:
                    raise ValueError("방문 기록 ID를 입력해 주세요.")
                target = store.find_target(cursor, kind, a)
                if not target:
                    raise ValueError("방문 기록을 찾을 수 없습니다.")
                locks.lock_018_destinations(cursor,kind,[target["target"]])
                _, rows, _ = load_reviews(cursor)
                if not any(v["visit_id"] == a and v["id"] == target["target"] for v in rows[kind]):
                    return "changed", "방문 대상이 변경되었습니다. 다시 확인해 주세요."
                save_review(cursor, kind, a, b, form.get("state"), rows)
            except ValueError as exc:
                conn.rollback()
                return "invalid", str(exc)
            conn.commit()
            return "saved", None
    finally:
        conn.close()


def check_018_reviews(cursor, raw, kind, visit_id, child_ids=()):
    """호출자가 같은 거래에서 pending 또는 invalid를 보고 롤백한다."""
    try:
        choices = json.loads(raw)
        if not isinstance(choices, dict):
            raise ValueError()
    except ValueError:
        return {"invalid": "중복 검토 입력을 확인해 주세요."}
    if kind=="trip":
        pending=verify_trip_reviews(cursor,visit_id,choices)
    elif child_ids:
        pending=verify_country_and_children(cursor,visit_id,child_ids,choices)
    else:
        pending=verify_new_reviews(cursor,kind,visit_id,choices)
    return {"pending": pending} if pending else None
