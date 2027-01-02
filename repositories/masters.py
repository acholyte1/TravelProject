from purpose_018 import valid_visit_statuses


def country_name_exists(cursor, name, name_ko, exclude_id=None):
    exclusion = "AND country_id <> %s" if exclude_id is not None else ""
    params = (name, name_ko) if exclude_id is None else (name, name_ko, exclude_id)
    cursor.execute(
        f"""
        SELECT country_id
        FROM country_list
        WHERE (country_name = %s OR country_name_ko = %s)
        {exclusion}
        LIMIT 1
        """,
        params,
    )
    return cursor.fetchone() is not None


def lock_country_names(cursor):
    # The connection releases this lock when it closes.
    cursor.execute("SELECT GET_LOCK('TravelProject.country_add', 5) AS acquired")
    return cursor.fetchone()["acquired"] == 1


def location_name_exists(cursor, country_id, name, name_ko, exclude_id=None, *, lock=False):
    exclusion = "AND location_id <> %s" if exclude_id is not None else ""
    params = (country_id, name, name_ko)
    if exclude_id is not None:
        params += (exclude_id,)
    locking_clause = "FOR UPDATE" if lock else ""
    cursor.execute(
        f"""
        SELECT location_id
        FROM location_list
        WHERE country_id = %s
          AND (location_name = %s OR location_name_ko = %s)
        {exclusion}
        LIMIT 1
        {locking_clause}
        """,
        params,
    )
    return cursor.fetchone() is not None


def lock_region(cursor, region_id):
    cursor.execute(
        "SELECT region_id FROM region_list WHERE region_id = %s FOR SHARE",
        (region_id,),
    )
    return cursor.fetchone()


def regions_for_list(cursor):
    cursor.execute(
        """
                SELECT region_id, region_name_ko
                FROM region_list
                ORDER BY region_name_ko
                """
    )
    return cursor.fetchall()


def country_choices(cursor):
    cursor.execute(
        """
                SELECT country_id,
                       COALESCE(NULLIF(country_name_ko, ''), country_name) AS country_name
                FROM country_list
                ORDER BY COALESCE(NULLIF(country_name_ko, ''), country_name)
                """
    )
    return cursor.fetchall()


def load_country(cursor, country_id):
    cursor.execute(
        f"""
                SELECT
                    country_id,
                    country_name,
                    country_name_ko,
                    vc.representative_status AS visit_status,
                    vc.visit_count,
                    vc.unlimited_visit_yn,
                    region_id,
                    avg_score, score_count, country_list.pick_yn, country_list.map_code
                FROM country_list
                JOIN country_visit_count_view vc USING (country_id)
                LEFT JOIN country_score_view USING (country_id)
                WHERE country_id = %s
                """,
        (country_id,),
    )
    return cursor.fetchone()


def load_location(cursor, location_id):
    cursor.execute(
        f"""
                SELECT
                    location_id,
                    country_id,
                    location_name,
                    location_name_ko,
                    vc.representative_status AS visit_status,
                    vc.visit_count,
                    vc.unlimited_visit_yn,
                    region_id,
                    avg_score, score_count, location_list.pick_yn
                FROM location_list
                JOIN location_visit_count_view vc USING (location_id)
                LEFT JOIN location_score_view USING (location_id)
                WHERE location_id = %s
                """,
        (location_id,),
    )
    return cursor.fetchone()


def lock_country(cursor, country_id):
    cursor.execute(
        "SELECT country_id FROM country_list WHERE country_id = %s FOR UPDATE",
        (int(country_id),),
    )
    return cursor.fetchone()


def insert_country(cursor, country_name, country_name_ko, region_id, pick_yn, code):
    cursor.execute("INSERT INTO country_list(country_name,country_name_ko,region_id,pick_yn,map_code) VALUES(%s,%s,%s,%s,%s)",
                   (country_name,country_name_ko,region_id,pick_yn,code))


def update_country(cursor, country_name, country_name_ko, region_id, pick_yn, code, country_id):
    cursor.execute("UPDATE country_list SET country_name=%s,country_name_ko=%s,region_id=%s,pick_yn=%s,map_code=%s WHERE country_id=%s",
                   (country_name,country_name_ko,region_id,pick_yn,code,country_id))


def insert_location(cursor, country_id, location_name, location_name_ko, region_id, pick_yn):
    cursor.execute("INSERT INTO location_list(country_id,location_name,location_name_ko,region_id,pick_yn) VALUES(%s,%s,%s,%s,%s)",
                   (int(country_id),location_name,location_name_ko,region_id,pick_yn))


def update_location(cursor, country_id, location_name, location_name_ko, region_id, pick_yn, location_id):
    cursor.execute("UPDATE location_list SET country_id=%s,location_name=%s,location_name_ko=%s,region_id=%s,pick_yn=%s WHERE location_id=%s",
                   (int(country_id),location_name,location_name_ko,region_id,pick_yn,location_id))


def fetch_linked_trips(cursor, kind, target_id):
    if kind == "country":
        cursor.execute(
            """
                    SELECT t.trip_id, t.trip_name, t.in_date, t.out_date,
                           tc.in_date AS start_date, tc.out_date AS end_date, s.country_score AS score
                    FROM trip_list t
                    JOIN trip_country_list tc ON tc.trip_id = t.trip_id
                    LEFT JOIN trip_country_score s USING (trip_country_id)
                    WHERE t.is_deleted = 0 AND tc.country_id = %s
                    ORDER BY t.in_date DESC, t.trip_id DESC, tc.in_date, tc.trip_country_id
                    """,
            (target_id,),
        )
    else:
        cursor.execute(
            """
                    SELECT t.trip_id, t.trip_name, t.in_date, t.out_date,
                           tl.location_in AS start_date, tl.location_out AS end_date, s.location_score AS score
                    FROM trip_list t
                    JOIN trip_location_list tl ON tl.trip_id = t.trip_id
                    LEFT JOIN trip_location_score s USING (trip_location_id)
                    WHERE t.is_deleted = 0 AND tl.location_id = %s
                    ORDER BY t.in_date DESC, t.trip_id DESC, tl.location_in, tl.trip_location_id
                    """,
            (target_id,),
        )
    return cursor.fetchall()


def fetch_cities(cursor, country_id, city_name, city_page):
    params = (country_id,)
    name_filter = ""
    if city_name:
        name_filter = "AND (LOCATE(%s, location_name) > 0 OR LOCATE(%s, location_name_ko) > 0)"
        params += (city_name, city_name)
    cursor.execute(
        f"SELECT COUNT(*) AS total FROM location_list WHERE country_id = %s {name_filter}",
        params,
    )
    page_size = 5
    city_pages = max(1, (cursor.fetchone()["total"] + page_size - 1) // page_size)
    city_page = min(city_pages, city_page)
    cursor.execute(
        f"""
                    SELECT location_id,
                           COALESCE(NULLIF(location_name_ko, ''), location_name) AS location_name,
                           vc.representative_status AS visit_status, vc.visit_count, vc.unlimited_visit_yn
                    FROM location_list
                    JOIN location_visit_count_view vc USING (location_id)
                    WHERE country_id = %s {name_filter}
                    ORDER BY location_name, location_id
                    LIMIT %s OFFSET %s
                    """,
        (*params, page_size, (city_page - 1) * page_size),
    )
    return cursor.fetchall(), city_page, city_pages


def fetch_country_page(cursor, filters, sort, direction):
    sort_columns = {
        "id": "country_id",
        "country": "COALESCE(NULLIF(country_name_ko, ''), country_name)",
        "status": "visit_status",
        "avg_score": "avg_score",
        "visit_count": "vc.visit_count",
        "region": "region_name",
    }
    if sort not in sort_columns:
        sort = "id"
    if direction not in {"asc", "desc"}:
        direction = "desc"
    where_clauses = []
    query_params = []

    if filters["country_id"].isdigit():
        where_clauses.append("country_id = %s")
        query_params.append(int(filters["country_id"]))
    if filters["country_name"]:
        where_clauses.append("(country_name LIKE %s OR country_name_ko LIKE %s)")
        query_params.extend(
            [f"%{filters['country_name']}%", f"%{filters['country_name']}%"]
        )
    if filters["visit_status"] in valid_visit_statuses():
        where_clauses.append("visit_status = %s")
        query_params.append(filters["visit_status"])
    if filters["visit_count"].isdigit():
        where_clauses.append("vc.visit_count = %s")
        query_params.append(int(filters["visit_count"]))
    if filters["region_id"].isdigit():
        where_clauses.append("region_id = %s")
        query_params.append(int(filters["region_id"]))

    where_sql = ""
    if where_clauses:
        where_sql = "WHERE " + " AND ".join(where_clauses)
    regions = regions_for_list(cursor)
    cursor.execute(
        f"""
                SELECT
                    country_id,
                    COALESCE(NULLIF(country_name_ko, ''), country_name) AS country_name,
                    visit_status,
                    vc.visit_count,
                    vc.unlimited_visit_yn,
                    region_id,
                    region_name_ko AS region_name, avg_score
                FROM country_region_view
                JOIN country_visit_count_view vc USING (country_id)
                LEFT JOIN country_score_view USING (country_id)
                {where_sql}
                ORDER BY {"avg_score IS NULL," if sort == "avg_score" else ""} {sort_columns[sort]} {direction.upper()}, country_id DESC
                """,
        query_params,
    )
    countries = cursor.fetchall()
    return countries, regions, sort, direction


def fetch_location_page(cursor, filters, sort, direction):
    sort_columns = {
        "id": "c.location_id",
        "country": "COALESCE(NULLIF(co.country_name_ko, ''), co.country_name)",
        "location": "COALESCE(NULLIF(c.location_name_ko, ''), c.location_name)",
        "status": "vc.representative_status",
        "avg_score": "avg_score",
        "visit_count": "vc.visit_count",
        "region": "r.region_name_ko",
    }
    if sort not in sort_columns:
        sort = "id"
    if direction not in {"asc", "desc"}:
        direction = "desc"
    where_clauses = []
    query_params = []

    if filters["location_id"].isdigit():
        where_clauses.append("c.location_id = %s")
        query_params.append(int(filters["location_id"]))
    if filters["country_id"].isdigit():
        where_clauses.append("c.country_id = %s")
        query_params.append(int(filters["country_id"]))
    if filters["location_name"]:
        where_clauses.append(
            "(c.location_name LIKE %s OR c.location_name_ko LIKE %s)"
        )
        query_params.extend(
            [f"%{filters['location_name']}%", f"%{filters['location_name']}%"]
        )
    if filters["visit_status"] in valid_visit_statuses():
        where_clauses.append(("vc.representative_status") + " = %s")
        query_params.append(filters["visit_status"])
    if filters["visit_count"].isdigit():
        where_clauses.append("vc.visit_count = %s")
        query_params.append(int(filters["visit_count"]))
    if filters["region_id"].isdigit():
        where_clauses.append("c.region_id = %s")
        query_params.append(int(filters["region_id"]))

    where_sql = ""
    if where_clauses:
        where_sql = "WHERE " + " AND ".join(where_clauses)
    countries = country_choices(cursor)
    regions = regions_for_list(cursor)
    cursor.execute(
        f"""
                SELECT
                    c.location_id,
                    c.country_id,
                    COALESCE(NULLIF(co.country_name_ko, ''), co.country_name) AS country_name,
                    COALESCE(NULLIF(c.location_name_ko, ''), c.location_name) AS location_name,
                    vc.representative_status AS visit_status,
                    vc.visit_count,
                    vc.unlimited_visit_yn,
                    c.region_id,
                    r.region_name_ko AS region_name, avg_score
                FROM location_list c
                JOIN location_visit_count_view vc USING (location_id)
                LEFT JOIN location_score_view scores ON scores.location_id = c.location_id
                INNER JOIN country_list co
                    ON c.country_id = co.country_id
                LEFT JOIN region_list r
                    ON c.region_id = r.region_id
                {where_sql}
                ORDER BY {"avg_score IS NULL," if sort == "avg_score" else ""} {sort_columns[sort]} {direction.upper()}, c.location_id DESC
                """,
        query_params,
    )
    locations = cursor.fetchall()
    return locations, countries, regions, sort, direction
