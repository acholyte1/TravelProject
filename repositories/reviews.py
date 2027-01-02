def find_target(cursor, kind, visit_id):
    if kind not in ("country", "location"):
        raise ValueError("Invalid review kind")
    cursor.execute(f"SELECT {kind}_id AS target FROM trip_{kind}_list WHERE trip_{kind}_id=%s", (visit_id,))
    return cursor.fetchone()


def delete_decision(cursor, kind, life_id, ordinary_id):
    if kind not in ("country", "location"):
        raise ValueError("Invalid review kind")
    table = f"trip_{kind}_review"
    cursor.execute(f"DELETE FROM {table} WHERE life_visit_id=%s AND ordinary_visit_id=%s",(life_id,ordinary_id))


def upsert_decision(cursor, kind, life_id, ordinary_id, state, life, ordinary):
    if kind not in ("country", "location"):
        raise ValueError("Invalid review kind")
    table = f"trip_{kind}_review"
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
