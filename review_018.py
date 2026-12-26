"""Persistent duplicate decisions. Called within the caller's write transaction."""
from purpose_018 import PURPOSE_LABELS, TRAVEL, REVIEW_STATES, UNREVIEWED, DUPLICATE, normalize_visit, review_candidates, periods_may_overlap
from dashboard_018 import load_dashboard


def prepare_reviews(data):
    trips={t["id"]:t for t in data["trips"]}
    decisions={(kind,r["life_visit_id"],r["ordinary_visit_id"]):r["state"]
               for kind,key in (("country","country_reviews"),("location","city_reviews")) for r in data.get(key,[])}
    rows={kind:[normalize_visit(r,trips[r["trip_id"]]) for r in data[key] if r["trip_id"] in trips]
          for kind,key in (("country","country_visits"),("location","city_visits"))}
    candidates=[]
    for kind,visits in rows.items():
        candidates.extend(review_candidates(kind,visits,decisions))
    return trips,rows,candidates


def load_reviews(cursor):
    data=load_dashboard(cursor)
    trips,rows,candidates=prepare_reviews(data)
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
    table=f"trip_{kind}_review"
    if state=="clear":
        cursor.execute(f"DELETE FROM {table} WHERE life_visit_id=%s AND ordinary_visit_id=%s",(life_id,ordinary_id))
        return
    visits={r["visit_id"]:r for r in rows[kind]}
    life,ordinary=visits.get(life_id),visits.get(ordinary_id)
    if not life or not ordinary or life["purpose"]!="LIFE" or ordinary["purpose"] not in TRAVEL or life["trip_id"]==ordinary["trip_id"] or (
        life["country_id"],life["id"])!=(ordinary["country_id"],ordinary["id"]):
        raise ValueError("같은 여행지의 LIFE 방문과 독립적인 일반/출장 방문을 연결해야 합니다.")
    if state==DUPLICATE and not periods_may_overlap(life["candidate_period"],ordinary["candidate_period"]):
        raise ValueError("기간이 명확하게 겹치지 않는 기록은 중복 확정할 수 없습니다.")
    # Both foreign keys enforce the destination and recorded trip identity.
    additional="location_id," if kind=="location" else ""
    extra="%s," if kind=="location" else ""
    params=(life_id,ordinary_id,life["trip_id"],ordinary["trip_id"],life["country_id"])
    if kind=="location": params+=(life["id"],)
    cursor.execute(f"""INSERT INTO {table}(life_visit_id,ordinary_visit_id,life_trip_id,ordinary_trip_id,country_id,{additional}state)
                     VALUES(%s,%s,%s,%s,%s,{extra}%s) ON DUPLICATE KEY UPDATE state=%s""",(*params,state,state))


def invalidate_review(cursor,kind,visit_id):
    if kind not in ("country","location"): raise ValueError("Invalid review kind")
    cursor.execute(f"DELETE FROM trip_{kind}_review WHERE life_visit_id=%s OR ordinary_visit_id=%s",(visit_id,visit_id))


def reconsider_review(cursor,kind,visit_id):
    if kind not in ("country","location"):
        raise ValueError("Invalid review kind")
    cursor.execute(f"UPDATE trip_{kind}_review SET state='unreviewed' WHERE life_visit_id=%s OR ordinary_visit_id=%s",(visit_id,visit_id))


def reconsider_trip_reviews(cursor,trip_id):
    for kind in ("country","location"):
        cursor.execute(f"UPDATE trip_{kind}_review SET state='unreviewed' WHERE life_trip_id=%s OR ordinary_trip_id=%s",(trip_id,trip_id))


def invalidate_trip_reviews(cursor,trip_id):
    for kind in ("country","location"):
        cursor.execute(f"DELETE FROM trip_{kind}_review WHERE life_trip_id=%s OR ordinary_trip_id=%s",(trip_id,trip_id))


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
