def fetch_trips(cursor, filters, sort, direction, in_date, out_date, period_start, period_end):
    sort_columns = {
        "id": "trip_id",
        "name": "trip_name",
        "in_date": "in_date",
        "out_date": "out_date",
        "stayed_day": "stayed_day",
    }
    if sort not in sort_columns:
        sort = "id"
    if direction not in {"asc", "desc"}:
        direction = "desc"
    where_clauses = ["is_deleted = 0"]
    query_params = []

    if filters["trip_name"]:
        where_clauses.append("trip_name LIKE %s")
        query_params.append(f"%{filters['trip_name']}%")
    if in_date:
        where_clauses.append("in_date = %s")
        query_params.append(in_date)
    if out_date:
        where_clauses.append("out_date = %s")
        query_params.append(out_date)
    if period_start:
        where_clauses.append("out_date >= %s")
        query_params.append(period_start)
    if period_end:
        where_clauses.append("in_date <= %s")
        query_params.append(period_end)

    where_sql = "WHERE " + " AND ".join(where_clauses)
    cursor.execute(
        f"""
                SELECT trip_id, trip_name, trip_memo, in_date, out_date, stayed_day
                FROM trip_list
                {where_sql}
                ORDER BY {sort_columns[sort]} {direction.upper()}, trip_id DESC
                """,
        query_params,
    )
    return cursor.fetchall(), sort, direction


def insert_trip(cursor, trip_name, trip_memo, in_date, out_date, stayed_day, visibility, trip_type):
    cursor.execute("INSERT INTO trip_list(trip_name,trip_memo,in_date,out_date,stayed_day,calendar_visible_yn,trip_type) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                   (trip_name,trip_memo,in_date,out_date,stayed_day,visibility,trip_type))


def get_trip(cursor, trip_id, *, lock=False):
    cursor.execute(
        f"""
                SELECT trip_id, trip_name, trip_memo, in_date, out_date, stayed_day, calendar_visible_yn, trip_type
                FROM trip_list
                WHERE trip_id = %s AND is_deleted = 0
                """ + (" FOR UPDATE" if lock else ""),
        (trip_id,),
    )
    return cursor.fetchone()


def update_trip(cursor, trip_name, trip_memo, in_date, out_date, stayed_day, visibility, trip_type, trip_id):
    cursor.execute("UPDATE trip_list SET trip_name=%s,trip_memo=%s,in_date=%s,out_date=%s,stayed_day=%s,calendar_visible_yn=%s,trip_type=%s WHERE trip_id=%s AND is_deleted=0",
                   (trip_name,trip_memo,in_date,out_date,stayed_day,visibility,trip_type,trip_id))


def lock_trip(cursor, trip_id):
    cursor.execute("SELECT trip_id FROM trip_list WHERE trip_id=%s AND is_deleted=0 FOR UPDATE", (trip_id,))
    return cursor.fetchone()


def mark_deleted(cursor, trip_id):
        cursor.execute(
            """
                UPDATE trip_list
                SET is_deleted = 1
                WHERE trip_id = %s AND is_deleted = 0
                """,
            (trip_id,),
        )


def lock_visit_trip(cursor, trip_id):
    cursor.execute("SELECT trip_id FROM trip_list WHERE trip_id = %s AND is_deleted = 0 FOR UPDATE",
                   (trip_id,))
    return cursor.fetchone()
