def load_timeline(cursor, trip_id):
    cursor.execute(
        f"""
        SELECT
            tc.trip_country_id,
            tc.country_id,
            COALESCE(NULLIF(c.country_name_ko, ''), c.country_name) AS country_name,
            tc.in_date,
            tc.out_date,
            tc.stayed_day,
            s.country_score AS score, tc.visit_purpose
        FROM trip_country_list tc
        LEFT JOIN trip_country_score s ON s.trip_country_id = tc.trip_country_id
        INNER JOIN country_list c
            ON tc.country_id = c.country_id
        WHERE tc.trip_id = %s
        ORDER BY tc.in_date IS NULL, tc.in_date, tc.trip_country_id
        """,
        (trip_id,),
    )
    trip_countries = cursor.fetchall()
    cursor.execute(
        f"""
        SELECT tl.trip_location_id, tl.country_id, tl.location_id,
               tl.location_in, tl.location_out, tl.stayed_day, tl.sort_order, tl.memo,
               (l.country_id <> tl.country_id) AS mismatch,
               COALESCE(NULLIF(mc.country_name_ko, ''), mc.country_name) AS master_country_name,
               COALESCE(NULLIF(l.location_name_ko, ''), l.location_name) AS location_name,
               COALESCE(NULLIF(c.country_name_ko, ''), c.country_name) AS country_name,
               s.location_score AS score, tl.trip_country_id, tl.visit_purpose
        FROM trip_location_list tl
        LEFT JOIN trip_location_score s ON s.trip_location_id = tl.trip_location_id
        JOIN location_list l ON l.location_id = tl.location_id
        JOIN country_list mc ON mc.country_id = l.country_id
        JOIN country_list c ON c.country_id = tl.country_id
        WHERE tl.trip_id = %s
        ORDER BY tl.location_in IS NULL, tl.location_in, tl.sort_order IS NULL, tl.sort_order, tl.trip_location_id
        """,
        (trip_id,),
    )
    cities = cursor.fetchall()
    return trip_countries, cities


def list_periods(cursor, kind, trip_id, target_id, exclude_id):
    table, target, pk, first, last = {
        "country": ("trip_country_list", "country_id", "trip_country_id", "in_date", "out_date"),
        "location": ("trip_location_list", "location_id", "trip_location_id", "location_in", "location_out"),
    }[kind]
    query = (
        f"SELECT {first} AS period_start, {last} AS period_end FROM {table} "
        f"WHERE trip_id = %s AND {target} = %s"
    )
    params = (trip_id, target_id)
    if exclude_id is not None:
        query += f" AND {pk} <> %s"
        params += (exclude_id,)
    # The caller locks the parent trip before any consistent read, so even under
    # REPEATABLE READ this snapshot includes the preceding writer's commit.
    cursor.execute(query, params)
    return cursor.fetchall()


def update_order(cursor, changes):
    cursor.executemany(
        "UPDATE trip_location_list SET sort_order=%s WHERE trip_id=%s AND trip_location_id=%s",
        changes,
    )


def lock_country_visits(cursor, trip_id):
    cursor.execute(
        """
        SELECT trip_country_id, country_id, in_date, out_date
        FROM trip_country_list WHERE trip_id = %s FOR UPDATE
        """,
        (trip_id,),
    )
    return cursor.fetchall()


def lock_child_visits(cursor, trip_id, country_id):
    cursor.execute(
        f"""
        SELECT country_id, location_id, location_in, location_out, trip_country_id FROM trip_location_list
        WHERE trip_id = %s AND country_id = %s FOR UPDATE
        """,
        (trip_id, country_id),
    )
    return cursor.fetchall()


def get_city_name(cursor, location_id):
    cursor.execute(
        "SELECT COALESCE(NULLIF(location_name_ko, ''), location_name) AS name "
        "FROM location_list WHERE location_id = %s",
        (location_id,),
    )
    return cursor.fetchone()


def lock_visit(cursor, kind, visit_id, trip_id):
    cursor.execute(
        f"SELECT {kind}_id FROM trip_{kind}_list "
        f"WHERE trip_{kind}_id = %s AND trip_id = %s FOR UPDATE", (visit_id, trip_id),
    )
    return cursor.fetchone()


def get_purpose(cursor, kind, visit_id):
    cursor.execute(f"SELECT purpose FROM trip_{kind}_purpose_view WHERE trip_{kind}_id=%s", (visit_id,))
    return cursor.fetchone()[0]


def write_score(cursor, kind, visit_id, action, value):
    if action == "cancel":
        cursor.execute(f"DELETE FROM trip_{kind}_score WHERE trip_{kind}_id = %s", (visit_id,))
    else:
        cursor.execute(
            f"INSERT INTO trip_{kind}_score (trip_{kind}_id, {kind}_score) VALUES (%s, %s) "
            f"ON DUPLICATE KEY UPDATE {kind}_score = %s", (visit_id, int(value), int(value)),
        )


def get_destination(cursor, kind, visit_id, trip_id):
    cursor.execute(f"SELECT {kind}_id AS target FROM trip_{kind}_list WHERE trip_{kind}_id=%s AND trip_id=%s",(visit_id,trip_id))
    return cursor.fetchone()


def get_score(cursor, kind, trip_id, visit_id):
    cursor.execute(
        f"SELECT s.{kind}_score AS score FROM trip_{kind}_score s "
        f"JOIN trip_{kind}_list v USING (trip_{kind}_id) "
        f"WHERE v.trip_id = %s AND v.trip_{kind}_id = %s",
        (trip_id, visit_id),
    )
    return cursor.fetchone()


def get_city_for_delete(cursor, trip_id, visit_id):
    cursor.execute(
        """SELECT trip_location_id, location_id, location_in, location_out, sort_order, memo
                       FROM trip_location_list WHERE trip_id=%s AND trip_location_id=%s""",
        (trip_id, visit_id))
    return cursor.fetchone()


def delete_visit(cursor, kind, visit_id, trip_id):
    if kind == "country":
        cursor.execute(
            "DELETE FROM trip_country_list WHERE trip_country_id = %s AND trip_id = %s",
            (visit_id, trip_id),
        )
    else:
        cursor.execute(
            "DELETE FROM trip_location_list WHERE trip_location_id = %s AND trip_id = %s",
            (visit_id, trip_id),
        )
    return cursor.rowcount


def get_country_visit(cursor, editing_trip_country_id, trip_id):
    cursor.execute(
        f"""
                        SELECT trip_country_id, country_id AS target_id, country_score AS score, visit_purpose, in_date, out_date
                        FROM trip_country_list
                        LEFT JOIN trip_country_score USING (trip_country_id)
                        WHERE trip_country_id = %s AND trip_id = %s
                        """,
        (editing_trip_country_id, trip_id),
    )
    return cursor.fetchone()


def find_country(cursor, country_id):
    cursor.execute(
        "SELECT country_id FROM country_list WHERE country_id = %s",
        (int(country_id),),
    )
    return cursor.fetchone()


def child_periods(cursor, editing_trip_country_id):
    cursor.execute("""SELECT location_id AS target, location_in, location_out
                                                  FROM trip_location_list WHERE trip_country_id=%s""",
                   (editing_trip_country_id,))
    return cursor.fetchall()


def insert_country_visit(cursor, trip_id, country_id, in_date, out_date, stayed_day):
    cursor.execute(
        """
                                    INSERT INTO trip_country_list
                                        (trip_id, country_id, in_date, out_date, stayed_day)
                                    VALUES (%s, %s, %s, %s, %s)
                                    """,
        (
            trip_id,
            int(country_id),
            in_date,
            out_date,
            stayed_day,
        ),
    )
    return cursor.lastrowid


def child_ids(cursor, editing_trip_country_id):
    cursor.execute("SELECT trip_location_id FROM trip_location_list WHERE trip_country_id=%s", (editing_trip_country_id,))
    return cursor.fetchall()


def update_country_visit(cursor, editing_trip_country_id, trip_id, country_id, in_date, out_date, stayed_day):
    cursor.execute(
        """
                                    DELETE s FROM trip_country_score s
                                    JOIN trip_country_list v USING (trip_country_id)
                                    WHERE v.trip_country_id = %s AND v.trip_id = %s AND v.country_id <> %s
                                    """,
        (editing_trip_country_id, trip_id, int(country_id)),
    )
    cursor.execute(
        """
                                    UPDATE trip_country_list
                                    SET country_id = %s,
                                        in_date = %s,
                                        out_date = %s,
                                        stayed_day = %s
                                    WHERE trip_country_id = %s AND trip_id = %s
                                    """,
        (
            int(country_id),
            in_date,
            out_date,
            stayed_day,
            editing_trip_country_id,
            trip_id,
        ),
    )


def set_country_purpose(cursor, override, editing_trip_country_id):
    cursor.execute("UPDATE trip_country_list SET visit_purpose=%s WHERE trip_country_id=%s", (override,editing_trip_country_id))


def list_countries(cursor):
    cursor.execute(
        """
                SELECT country_id,
                       COALESCE(NULLIF(country_name_ko, ''), country_name) AS country_name
                FROM country_list
                ORDER BY COALESCE(NULLIF(country_name_ko, ''), country_name)
                """
    )
    return cursor.fetchall()


def list_options(cursor, trip_id):
    cursor.execute(
        """
                SELECT l.country_id, l.location_id,
                       COALESCE(NULLIF(l.location_name_ko, ''), l.location_name) AS location_name
                FROM location_list l
                WHERE l.country_id IN (SELECT country_id FROM trip_country_list WHERE trip_id = %s)
                ORDER BY location_name, l.location_id
                """,
        (trip_id,),
    )
    return cursor.fetchall()


def get_trip_country(cursor, trip_id, country_id):
    cursor.execute(
        """
                SELECT
                    t.trip_id,
                    t.trip_name,
                    t.in_date AS trip_in_date,
                    t.out_date AS trip_out_date,
                    tc.trip_country_id,
                    tc.in_date AS country_in_date,
                    tc.out_date AS country_out_date,
                    c.country_id,
                    COALESCE(NULLIF(c.country_name_ko, ''), c.country_name) AS country_name
                FROM trip_country_list tc
                INNER JOIN trip_list t
                    ON tc.trip_id = t.trip_id
                INNER JOIN country_list c
                    ON tc.country_id = c.country_id
                WHERE tc.trip_id = %s
                  AND tc.country_id = %s
                  AND t.is_deleted = 0
                ORDER BY tc.trip_country_id
                LIMIT 1
                """,
        (trip_id, country_id),
    )
    return cursor.fetchone()


def list_parents(cursor, trip_id, country_id):
    cursor.execute("SELECT trip_country_id AS visit_id, trip_id, country_id, in_date AS `start`, out_date AS `end` FROM trip_country_list WHERE trip_id=%s AND country_id=%s ORDER BY trip_country_id", (trip_id,country_id))
    return cursor.fetchall()


def get_city_visit(cursor, editing_trip_location_id, trip_id, country_id):
    cursor.execute(
        f"""
                        SELECT trip_location_id, location_id, location_id AS target_id, location_score AS score,
                               location_in, location_out, sort_order, memo, trip_country_id, visit_purpose
                        FROM trip_location_list
                        LEFT JOIN trip_location_score USING (trip_location_id)
                        WHERE trip_location_id = %s
                          AND trip_id = %s
                          AND country_id = %s
                        """,
        (editing_trip_location_id, trip_id, country_id),
    )
    return cursor.fetchone()


def find_location(cursor, location_id, country_id):
    cursor.execute(
        """
                        SELECT location_id
                        FROM location_list
                        WHERE location_id = %s AND country_id = %s
                        """,
        (int(location_id), country_id),
    )
    return cursor.fetchone()


def insert_city_visit(cursor, trip_id, country_id, location_id, location_in, location_out, stayed_day):
    cursor.execute(
        """
                                INSERT INTO trip_location_list
                                    (trip_id, country_id, location_id, location_in, location_out, stayed_day)
                                VALUES (%s, %s, %s, %s, %s, %s)
                                """,
        (
            trip_id,
            country_id,
            int(location_id),
            location_in,
            location_out,
            stayed_day,
        ),
    )
    return cursor.lastrowid


def update_city_visit(cursor, editing_trip_location_id, trip_id, country_id, location_id, location_in, location_out, stayed_day):
    cursor.execute(
        """
                                DELETE s FROM trip_location_score s
                                JOIN trip_location_list v USING (trip_location_id)
                                WHERE v.trip_location_id = %s AND v.trip_id = %s AND v.location_id <> %s
                                """,
        (editing_trip_location_id, trip_id, int(location_id)),
    )
    # MySQL evaluates single-table SET assignments left to right.
    # Compare the old location_in before assigning its new value.
    cursor.execute(
        """
                                UPDATE trip_location_list
                                SET sort_order = IF(location_in <=> %s, sort_order, NULL),
                                    location_id = %s,
                                    location_in = %s,
                                    location_out = %s,
                                    stayed_day = %s
                                WHERE trip_location_id = %s
                                  AND trip_id = %s
                                  AND country_id = %s
                                """,
        (
            location_in,
            int(location_id),
            location_in,
            location_out,
            stayed_day,
            editing_trip_location_id,
            trip_id,
            country_id,
        ),
    )


def set_city_parent(cursor, parent_id, override, editing_trip_location_id):
    cursor.execute("UPDATE trip_location_list SET trip_country_id=%s,visit_purpose=%s WHERE trip_location_id=%s",(parent_id,override,editing_trip_location_id))


def update_memo(cursor, memo, editing_trip_location_id):
    cursor.execute("UPDATE trip_location_list SET memo=%s WHERE trip_location_id=%s",
                   (memo, editing_trip_location_id))


def list_locations(cursor, country_id):
    cursor.execute(
        """
                SELECT location_id,
                       COALESCE(NULLIF(location_name_ko, ''), location_name) AS location_name
                FROM location_list
                WHERE country_id = %s
                ORDER BY COALESCE(NULLIF(location_name_ko, ''), location_name)
                """,
        (country_id,),
    )
    return cursor.fetchall()


def visited_locations(cursor, trip_id, country_id):
    cursor.execute(
        f"""
                SELECT
                    tl.trip_location_id,
                    tl.location_id, tl.memo, tl.sort_order,
                    COALESCE(NULLIF(l.location_name_ko, ''), l.location_name) AS location_name,
                    tl.location_in,
                    tl.location_out,
                    tl.stayed_day, tl.trip_country_id, tl.visit_purpose
                FROM trip_location_list tl
                INNER JOIN location_list l
                    ON tl.location_id = l.location_id
                WHERE tl.trip_id = %s
                  AND tl.country_id = %s
                ORDER BY tl.location_in, tl.sort_order IS NULL, tl.sort_order, tl.trip_location_id
                """,
        (trip_id, country_id),
    )
    return cursor.fetchall()
