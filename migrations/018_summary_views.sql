-- Use only after the 018 additive schema and approved data conversion.
-- Physical unlimited_visit_yn is deliberately never read by these views.
CREATE OR REPLACE SQL SECURITY INVOKER VIEW trip_country_purpose_view AS
SELECT v.trip_country_id,v.trip_id,v.country_id,
       COALESCE(v.visit_purpose,t.trip_type) AS purpose
FROM trip_country_list v JOIN trip_list t USING(trip_id)
WHERE t.is_deleted=0;

CREATE OR REPLACE SQL SECURITY INVOKER VIEW trip_location_purpose_view AS
SELECT v.trip_location_id,v.trip_id,v.country_id,v.location_id,
       COALESCE(v.visit_purpose,p.visit_purpose,t.trip_type) AS purpose
FROM trip_location_list v JOIN trip_list t ON t.trip_id=v.trip_id
LEFT JOIN trip_country_list p ON p.trip_country_id=v.trip_country_id
 AND p.trip_id=v.trip_id AND p.country_id=v.country_id
WHERE t.is_deleted=0;

CREATE OR REPLACE SQL SECURITY INVOKER VIEW country_visit_purpose_union_view AS
SELECT trip_id,country_id,purpose FROM trip_country_purpose_view
UNION ALL
SELECT trip_id,country_id,purpose FROM trip_location_purpose_view;

CREATE OR REPLACE SQL SECURITY INVOKER VIEW location_visit_summary_view AS
SELECT m.location_id,m.pick_yn,
       COALESCE(a.actual_visit_count,0) AS actual_visit_count,
       CASE a.priority WHEN 4 THEN 'LIFE' WHEN 3 THEN 'WORK' WHEN 2 THEN 'TRIP'
       ELSE CASE WHEN m.visit_status IN ('WORK','TRIP') THEN m.visit_status
                 WHEN m.pick_yn='Y' OR a.priority=1 THEN 'PICK' ELSE NULL END END AS representative_status
FROM location_list m
LEFT JOIN (
  SELECT location_id,COUNT(DISTINCT CASE WHEN purpose IN ('TRIP','WORK','LIFE') THEN trip_id END) AS actual_visit_count,
    MAX(CASE purpose WHEN 'LIFE' THEN 4 WHEN 'WORK' THEN 3 WHEN 'TRIP' THEN 2 WHEN 'PICK' THEN 1 ELSE 0 END) AS priority
  FROM trip_location_purpose_view GROUP BY location_id
) a ON a.location_id=m.location_id;

CREATE OR REPLACE SQL SECURITY INVOKER VIEW country_visit_summary_view AS
SELECT m.country_id,m.pick_yn,
       COALESCE(a.actual_visit_count,0) AS actual_visit_count,
       CASE a.priority WHEN 4 THEN 'LIFE' WHEN 3 THEN 'WORK' WHEN 2 THEN 'TRIP'
       ELSE CASE WHEN m.visit_status IN ('WORK','TRIP') THEN m.visit_status
                 WHEN m.pick_yn='Y' OR a.priority=1 OR COALESCE(p.city_pick,0)=1 THEN 'PICK' ELSE NULL END END AS representative_status
FROM country_list m
LEFT JOIN (
  SELECT country_id,COUNT(DISTINCT CASE WHEN purpose IN ('TRIP','WORK','LIFE') THEN trip_id END) AS actual_visit_count,
    MAX(CASE purpose WHEN 'LIFE' THEN 4 WHEN 'WORK' THEN 3 WHEN 'TRIP' THEN 2 WHEN 'PICK' THEN 1 ELSE 0 END) AS priority
  FROM country_visit_purpose_union_view GROUP BY country_id
) a ON a.country_id=m.country_id
LEFT JOIN (
  SELECT l.country_id,MAX(s.representative_status='PICK') AS city_pick
  FROM location_list l JOIN location_visit_summary_view s USING(location_id)
  GROUP BY l.country_id
) p ON p.country_id=m.country_id;

CREATE OR REPLACE SQL SECURITY INVOKER VIEW country_visit_count_view AS
SELECT country_id, CASE WHEN representative_status='LIFE' THEN 'Y' ELSE 'N' END AS unlimited_visit_yn,
       actual_visit_count,CASE WHEN representative_status='LIFE' THEN NULL ELSE actual_visit_count END AS visit_count,
       representative_status
FROM country_visit_summary_view;

CREATE OR REPLACE SQL SECURITY INVOKER VIEW location_visit_count_view AS
SELECT location_id, CASE WHEN representative_status='LIFE' THEN 'Y' ELSE 'N' END AS unlimited_visit_yn,
       actual_visit_count,CASE WHEN representative_status='LIFE' THEN NULL ELSE actual_visit_count END AS visit_count,
       representative_status
FROM location_visit_summary_view;

CREATE OR REPLACE SQL SECURITY INVOKER VIEW country_region_view AS
SELECT c.country_id,c.country_name,c.country_name_ko,v.representative_status AS visit_status,v.visit_count,
       r.region_id,r.region_name,r.region_name_ko
FROM country_list c JOIN country_visit_count_view v USING(country_id)
LEFT JOIN region_list r ON c.region_id=r.region_id;
