def load_dashboard(cursor):
    queries = {
        "regions": "SELECT region_id AS id,region_name_ko AS name FROM region_list ORDER BY region_id",
        "countries": """SELECT country_id AS id,country_name AS en,COALESCE(NULLIF(country_name_ko,''),country_name) AS name,
                         region_id,visit_status AS legacy_status,pick_yn,map_code FROM country_list""",
        "cities": """SELECT location_id AS id,country_id,COALESCE(NULLIF(location_name_ko,''),location_name) AS name,
                    visit_status AS legacy_status,pick_yn FROM location_list""",
        "trips": """SELECT trip_id AS id,trip_name AS name,in_date AS `start`,out_date AS `end`,
                    calendar_visible_yn AS visible,trip_type FROM trip_list WHERE is_deleted=0""",
        "country_visits": """SELECT v.trip_country_id AS visit_id,v.trip_id,v.country_id AS id,v.country_id,
                       v.in_date AS `start`,v.out_date AS `end`,s.country_score AS score,p.purpose
                       FROM trip_country_list v JOIN trip_country_purpose_view p USING(trip_country_id)
                       LEFT JOIN trip_country_score s USING(trip_country_id)""",
        "city_visits": """SELECT v.trip_location_id AS visit_id,v.trip_id,v.location_id AS id,v.country_id,v.trip_country_id,
                       v.location_in AS `start`,v.location_out AS `end`,s.location_score AS score,v.memo,
                       EXISTS(SELECT 1 FROM trip_location_url u WHERE u.trip_location_id=v.trip_location_id) AS has_link,p.purpose
                       FROM trip_location_list v JOIN trip_location_purpose_view p USING(trip_location_id)
                       LEFT JOIN trip_location_score s USING(trip_location_id)""",
        "country_reviews": "SELECT life_visit_id,ordinary_visit_id,state FROM trip_country_review",
        "city_reviews": "SELECT life_visit_id,ordinary_visit_id,state FROM trip_location_review",
    }
    result = {}
    for key, sql in queries.items():
        cursor.execute(sql)
        result[key] = list(cursor.fetchall())
    return result


def start_snapshot(cursor):
    # A consistent snapshot across all dashboard queries, without any writes.
    cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
    cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
