-- Signed difference = actual minus manual. Unlimited entries have no manual count.
SELECT m.country_id, m.country_name, m.country_name_ko, v.unlimited_visit_yn,
       m.visit_count AS manual_visit_count, v.visit_count AS auto_visit_count,
       v.actual_visit_count,
       CAST(v.actual_visit_count AS SIGNED) - m.visit_count AS actual_minus_manual,
       NOT (m.visit_count <=> v.visit_count) AS display_differs
FROM country_list AS m
JOIN country_visit_count_view AS v ON v.country_id = m.country_id
ORDER BY display_differs DESC, m.country_id;

-- Signed difference = actual minus manual. Unlimited entries have no manual count.
SELECT m.location_id, m.location_name, m.location_name_ko,
       c.country_name, c.country_name_ko, v.unlimited_visit_yn,
       m.visit_count AS manual_visit_count, v.visit_count AS auto_visit_count,
       v.actual_visit_count,
       CAST(v.actual_visit_count AS SIGNED) - m.visit_count AS actual_minus_manual,
       NOT (m.visit_count <=> v.visit_count) AS display_differs
FROM location_list AS m
JOIN country_list AS c ON c.country_id = m.country_id
JOIN location_visit_count_view AS v ON v.location_id = m.location_id
ORDER BY display_differs DESC, m.location_id;
