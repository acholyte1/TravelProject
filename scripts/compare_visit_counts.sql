-- Compare display values NULL-safely. Keep actual counts visible for unlimited entries.
SELECT m.country_id, m.country_name, v.unlimited_visit_yn,
       m.visit_count AS manual_visit_count, v.visit_count AS auto_visit_count,
       v.actual_visit_count, NOT (m.visit_count <=> v.visit_count) AS display_differs
FROM country_list AS m
JOIN country_visit_count_view AS v ON v.country_id = m.country_id
ORDER BY display_differs DESC, m.country_id;

-- Compare display values NULL-safely. Keep actual counts visible for unlimited entries.
SELECT m.location_id, m.location_name, v.unlimited_visit_yn,
       m.visit_count AS manual_visit_count, v.visit_count AS auto_visit_count,
       v.actual_visit_count, NOT (m.visit_count <=> v.visit_count) AS display_differs
FROM location_list AS m
JOIN location_visit_count_view AS v ON v.location_id = m.location_id
ORDER BY display_differs DESC, m.location_id;
