-- Multiple rows may represent separate stays within one trip.
SELECT x.trip_id, x.country_id, COUNT(*) AS mapping_rows
FROM trip_country_list AS x
JOIN trip_list AS t ON t.trip_id = x.trip_id
WHERE t.is_deleted = 0
GROUP BY x.trip_id, x.country_id
HAVING COUNT(*) > 1
ORDER BY x.trip_id, x.country_id;

-- Multiple rows may represent separate stays within one trip.
SELECT x.trip_id, x.location_id, COUNT(*) AS mapping_rows
FROM trip_location_list AS x
JOIN trip_list AS t ON t.trip_id = x.trip_id
WHERE t.is_deleted = 0
GROUP BY x.trip_id, x.location_id
HAVING COUNT(*) > 1
ORDER BY x.trip_id, x.location_id;

-- Check the country recorded on each city visit independently of the city master.
SELECT x.trip_location_id, x.trip_id, x.location_id, x.country_id
FROM trip_location_list AS x
JOIN trip_list AS t ON t.trip_id = x.trip_id
WHERE t.is_deleted = 0
  AND NOT EXISTS (
      SELECT 1 FROM trip_country_list AS c
      WHERE c.trip_id = x.trip_id AND c.country_id = x.country_id
  )
ORDER BY x.trip_location_id;

SELECT x.trip_location_id, x.trip_id, x.location_id,
       x.country_id AS mapped_country_id, l.country_id AS master_country_id
FROM trip_location_list AS x
JOIN trip_list AS t ON t.trip_id = x.trip_id
JOIN location_list AS l ON l.location_id = x.location_id
WHERE t.is_deleted = 0 AND x.country_id <> l.country_id
ORDER BY x.trip_location_id;
