def fetch_trip_urls(cursor, trip_id):
    cursor.execute(
        """SELECT trip_url_id AS id, title, url, platform, sort_order, created_at, updated_at
           FROM trip_url WHERE trip_id=%s ORDER BY sort_order, trip_url_id""", (trip_id,))
    return list(cursor.fetchall())


def save_trip_urls(cursor, trip_id, existing, rows):
    previous = {item["id"]: item for item in existing}
    for index, row in enumerate(rows):
        values = (row["title"], row["url"], row["platform"], index)
        key = row.get("id")
        if key is None:
            cursor.execute(
                "INSERT INTO trip_url(title,url,platform,sort_order,trip_id) VALUES(%s,%s,%s,%s,%s)",
                (*values, trip_id))
        else:
            old = previous.pop(key)
            if values != (old["title"], old["url"], old["platform"], old["sort_order"]):
                cursor.execute(
                    """UPDATE trip_url SET title=%s, url=%s, platform=%s, sort_order=%s
                       WHERE trip_id=%s AND trip_url_id=%s""", (*values, trip_id, key))
    for key in previous:
        cursor.execute("DELETE FROM trip_url WHERE trip_id=%s AND trip_url_id=%s", (trip_id, key))


def fetch_visit_urls(cursor, trip_id, visit_id=None, country_id=None):
    conditions = ["v.trip_id = %s"]
    params = [trip_id]
    if visit_id is not None:
        conditions.append("u.trip_location_id = %s")
        params.append(visit_id)
    if country_id is not None:
        conditions.append("v.country_id = %s")
        params.append(country_id)
    cursor.execute(
        """SELECT u.trip_location_id, u.trip_location_url_id AS id, u.title, u.url,
                  u.platform, u.visit_date, u.sort_order, u.created_at, u.updated_at
           FROM trip_location_url u JOIN trip_location_list v USING (trip_location_id)
           WHERE """ + " AND ".join(conditions) +
        " ORDER BY u.trip_location_id, u.visit_date IS NULL, u.visit_date, u.sort_order, u.trip_location_url_id", tuple(params),
    )
    return cursor.fetchall()


def save_urls(cursor, visit_id, existing, rows):
    if rows is None:
        return
    previous = {row["id"]: row for row in existing}
    for index, row in enumerate(rows):
        values = (row["title"], row["url"], row["platform"], row["visit_date"], row.get("sort_order", index))
        if row.get("id") is None:
            cursor.execute(
                """INSERT INTO trip_location_url (title, url, platform, visit_date, sort_order, trip_location_id)
                   VALUES (%s, %s, %s, %s, %s, %s)""", (*values, visit_id))
        else:
            old = previous.pop(row["id"])
            if values != (old["title"], old["url"], old["platform"], old["visit_date"], old["sort_order"]):
                cursor.execute(
                    """UPDATE trip_location_url SET title=%s, url=%s, platform=%s, visit_date=%s, sort_order=%s
                       WHERE trip_location_id=%s AND trip_location_url_id=%s""",
                    (*values, visit_id, row["id"]))
    for key in previous:
        cursor.execute("DELETE FROM trip_location_url WHERE trip_location_id=%s AND trip_location_url_id=%s",
                       (visit_id, key))
