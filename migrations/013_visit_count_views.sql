CREATE SQL SECURITY INVOKER VIEW country_visit_count_view AS
SELECT m.country_id, m.unlimited_visit_yn,
       COALESCE(a.actual_visit_count, 0) AS actual_visit_count,
       CASE WHEN m.unlimited_visit_yn = 'Y' THEN NULL
            ELSE COALESCE(a.actual_visit_count, 0)
       END AS visit_count
FROM country_list AS m
LEFT JOIN (
    SELECT x.country_id, COUNT(DISTINCT x.trip_id) AS actual_visit_count
    FROM trip_country_list AS x
    JOIN trip_list AS t ON t.trip_id = x.trip_id
    WHERE t.is_deleted = 0
    GROUP BY x.country_id
) AS a ON a.country_id = m.country_id;

CREATE SQL SECURITY INVOKER VIEW location_visit_count_view AS
SELECT m.location_id, m.unlimited_visit_yn,
       COALESCE(a.actual_visit_count, 0) AS actual_visit_count,
       CASE WHEN m.unlimited_visit_yn = 'Y' THEN NULL
            ELSE COALESCE(a.actual_visit_count, 0)
       END AS visit_count
FROM location_list AS m
LEFT JOIN (
    SELECT x.location_id, COUNT(DISTINCT x.trip_id) AS actual_visit_count
    FROM trip_location_list AS x
    JOIN trip_list AS t ON t.trip_id = x.trip_id
    WHERE t.is_deleted = 0
    GROUP BY x.location_id
) AS a ON a.location_id = m.location_id;
