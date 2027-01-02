from purpose_018 import valid_visit_statuses


def fetch_calendar_rows(cursor):
    cursor.execute(f"SELECT trip_id, trip_name, trip_memo, calendar_visible_yn, in_date, out_date, trip_type FROM trip_list WHERE is_deleted = 0 AND calendar_visible_yn = 'Y'")
    trips = cursor.fetchall()
    cursor.execute(f"""
                SELECT tc.trip_id, tc.country_id, tc.in_date, tc.out_date,
                       COALESCE(NULLIF(c.country_name_ko, ''), c.country_name) AS name, p.purpose
                FROM trip_country_list tc JOIN country_list c ON c.country_id = tc.country_id
                JOIN trip_country_purpose_view p USING(trip_country_id)
                JOIN trip_list t ON t.trip_id = tc.trip_id WHERE t.is_deleted = 0 AND t.calendar_visible_yn = 'Y'
            """)
    countries = cursor.fetchall()
    cursor.execute(f"""
                SELECT tl.trip_id, tl.country_id, tl.location_id, tl.location_in, tl.location_out,
                       COALESCE(NULLIF(l.location_name_ko, ''), l.location_name) AS name, p.purpose
                FROM trip_location_list tl JOIN location_list l ON l.location_id = tl.location_id
                JOIN trip_location_purpose_view p USING(trip_location_id)
                JOIN trip_list t ON t.trip_id = tl.trip_id WHERE t.is_deleted = 0 AND t.calendar_visible_yn = 'Y'
            """)
    locations = cursor.fetchall()
    return trips, countries, locations


def load_options(cursor, calendar_only, dashboard_scope):
    visibility = "AND t.calendar_visible_yn = 'Y'" if calendar_only else ""
    trip_name = ("CASE WHEN t.calendar_visible_yn = 'N' THEN CONCAT(trip_name, ' (만년달력 숨김)') "
                 "ELSE trip_name END" if dashboard_scope else "trip_name")
    cursor.execute(f"""
                SELECT trip_id AS id, {trip_name} AS name, CAST(in_date AS CHAR) AS start_date
                FROM trip_list t WHERE t.is_deleted = 0 {visibility} ORDER BY in_date DESC, trip_id DESC
            """)
    options = {"trip": cursor.fetchall()}
    for kind in ("country", "location"):
        parent = ", country_id" if kind == "location" else ""
        cursor.execute(f"""
                    SELECT {kind}_id AS id, {kind}_name AS en,
                           COALESCE(NULLIF({kind}_name_ko, ''), {kind}_name) AS name
                           {parent}
                    FROM {kind}_list ORDER BY name, id
                """)
        options[kind] = cursor.fetchall()
        visit_parent = ", v.country_id" if (calendar_only or dashboard_scope) and kind == "location" else ""
        cursor.execute(f"""
                    SELECT DISTINCT v.trip_id, v.{kind}_id AS id{visit_parent}
                    FROM trip_{kind}_list v JOIN trip_list t ON t.trip_id = v.trip_id
                    WHERE t.is_deleted = 0 {visibility}
                """)
        options[kind + "_visits"] = cursor.fetchall()
    return options


def resolve_country_ids(cities):
    """도시와 해당 국가를 같은 SELECT에서 찾는 조건과 바인딩 값."""
    marks = ", ".join(["%s"] * len(cities))
    return f"""
            ((kind = 'location' AND id IN ({marks})) OR
             (kind = 'country' AND id IN (
                SELECT country_id FROM location_list WHERE location_id IN ({marks})
             )))
        """, cities * 2


def search_records(cursor, query, kind, region, status, sort, direction, min_score, max_score, filters):
    sort_columns = {
        "name": "name",
        "kind": "kind",
        "region": "region_name",
        "status": "visit_status",
        "visit_count": "visit_count",
        "avg_score": "avg_score",
    }
    kind_values = {
        "country": "country",
        "location": "location",
        "국가": "country",
        "도시": "location",
    }
    if sort not in sort_columns:
        sort = "name"
    if direction not in {"asc", "desc"}:
        direction = "asc"
    trips = filters["trip_id"]
    countries = filters["country_id"]
    cities = filters["location_id"]
    where_clauses = []
    query_params = []

    if query:
        where_clauses.append(
            "(name LIKE %s OR location_name_en LIKE %s "
            "OR country_name LIKE %s OR country_name_en LIKE %s)"
        )
        query_params.extend([f"%{query}%"] * 4)
    if kind in kind_values:
        where_clauses.append("kind = %s")
        query_params.append(kind_values[kind])
    if region:
        where_clauses.append("region_name = %s")
        query_params.append(region)
    if status in valid_visit_statuses():
        where_clauses.append("visit_status = %s")
        query_params.append(status)

    if min_score is not None:
        where_clauses.append("avg_score >= %s")
        query_params.append(min_score)
    if max_score is not None:
        where_clauses.append("avg_score <= %s")
        query_params.append(max_score)

    def placeholders(ids):
        return ", ".join(["%s"] * len(ids))

    if countries:
        where_clauses.append(f"country_id IN ({placeholders(countries)})")
        query_params.extend(countries)
    if cities:
        clause, values = resolve_country_ids(cities)
        where_clauses.append(clause)
        query_params.extend(values)
    if trips:
        visits = []
        for destination in ("country", "location"):
            visits.append(f"""
                (kind = '{destination}' AND EXISTS (
                    SELECT 1 FROM trip_{destination}_list v
                    JOIN trip_list t ON t.trip_id = v.trip_id
                    WHERE v.{destination}_id = travel_records.id
                      AND t.is_deleted = 0 AND v.trip_id IN ({placeholders(trips)})
                ))
            """)
            query_params.extend(trips)
        where_clauses.append("(" + " OR ".join(visits) + ")")

    where_sql = ""
    if where_clauses:
        where_sql = "WHERE " + " AND ".join(where_clauses)

    # Unrated destinations always follow rated ones, regardless of direction.
    order_sql = f"{sort_columns[sort]} {direction.upper()}, kind ASC, id DESC"
    if sort == "avg_score":
        order_sql = "avg_score IS NULL ASC, " + order_sql
    cursor.execute(
        f"""
                SELECT
                    id,
                    kind,
                    name,
                    country_name,
                    region_name,
                    visit_status,
                    visit_count,
                    unlimited_visit_yn,
                    avg_score,
                    score_count
                FROM (
                    SELECT
                        c.country_id AS id, c.country_id,
                        'country' AS kind,
                        COALESCE(NULLIF(c.country_name_ko, ''), c.country_name) AS name,
                        c.country_name AS location_name_en,
                        COALESCE(NULLIF(c.country_name_ko, ''), c.country_name) AS country_name,
                        c.country_name AS country_name_en,
                        r.region_name_ko AS region_name,
                        vc.representative_status AS visit_status,
                        vc.visit_count AS visit_count,
                        vc.unlimited_visit_yn AS unlimited_visit_yn,
                        scores.avg_score AS avg_score,
                        COALESCE(scores.score_count, 0) AS score_count
                    FROM country_list c
                    JOIN country_visit_count_view vc USING (country_id)
                    LEFT JOIN country_score_view scores ON scores.country_id = c.country_id
                    LEFT JOIN region_list r
                        ON c.region_id = r.region_id

                    UNION ALL

                    SELECT
                        l.location_id AS id, l.country_id,
                        'location' AS kind,
                        COALESCE(NULLIF(l.location_name_ko, ''), l.location_name) AS name,
                        l.location_name AS location_name_en,
                        COALESCE(NULLIF(c.country_name_ko, ''), c.country_name) AS country_name,
                        c.country_name AS country_name_en,
                        COALESCE(lr.region_name_ko, cr.region_name_ko) AS region_name,
                        vc.representative_status AS visit_status,
                        vc.visit_count AS visit_count,
                        vc.unlimited_visit_yn AS unlimited_visit_yn,
                        scores.avg_score AS avg_score,
                        COALESCE(scores.score_count, 0) AS score_count
                    FROM location_list l
                    JOIN location_visit_count_view vc USING (location_id)
                    LEFT JOIN location_score_view scores ON scores.location_id = l.location_id
                    INNER JOIN country_list c
                        ON l.country_id = c.country_id
                    LEFT JOIN region_list lr
                        ON l.region_id = lr.region_id
                    LEFT JOIN region_list cr
                        ON c.region_id = cr.region_id
                ) travel_records
                {where_sql}
                ORDER BY {order_sql}
                """,
        query_params,
    )
    items = cursor.fetchall()
    return items
