ALTER TABLE trip_country_score
    MODIFY country_score INT NOT NULL,
    ADD CONSTRAINT chk_country_score_range CHECK (country_score BETWEEN 1 AND 10),
    ADD CONSTRAINT uq_trip_country_score_visit UNIQUE (trip_country_id),
    DROP FOREIGN KEY fk_country_score_trip_country,
    DROP INDEX fk_country_score_trip_country;
ALTER TABLE trip_country_score
    ADD CONSTRAINT fk_country_score_trip_country FOREIGN KEY (trip_country_id) REFERENCES trip_country_list (trip_country_id) ON DELETE CASCADE;

ALTER TABLE trip_location_score
    MODIFY location_score INT NOT NULL,
    ADD CONSTRAINT chk_location_score_range CHECK (location_score BETWEEN 1 AND 10),
    ADD CONSTRAINT uq_trip_location_score_visit UNIQUE (trip_location_id),
    DROP FOREIGN KEY fk_location_score_trip_location,
    DROP INDEX fk_location_score_trip_location;
ALTER TABLE trip_location_score
    ADD CONSTRAINT fk_location_score_trip_location FOREIGN KEY (trip_location_id) REFERENCES trip_location_list (trip_location_id) ON DELETE CASCADE;

CREATE SQL SECURITY INVOKER VIEW country_score_view AS
SELECT m.country_id, a.avg_score, COALESCE(a.score_count, 0) AS score_count
FROM country_list m
LEFT JOIN (
    SELECT v.country_id, AVG(CAST(s.country_score AS DECIMAL(20,12))) AS avg_score,
           COUNT(*) AS score_count
    FROM trip_country_score s
    JOIN trip_country_list v ON v.trip_country_id = s.trip_country_id
    JOIN trip_list t ON t.trip_id = v.trip_id
    WHERE t.is_deleted = 0
    GROUP BY v.country_id
) a ON a.country_id = m.country_id;

CREATE SQL SECURITY INVOKER VIEW location_score_view AS
SELECT m.location_id, a.avg_score, COALESCE(a.score_count, 0) AS score_count
FROM location_list m
LEFT JOIN (
    SELECT v.location_id, AVG(CAST(s.location_score AS DECIMAL(20,12))) AS avg_score,
           COUNT(*) AS score_count
    FROM trip_location_score s
    JOIN trip_location_list v ON v.trip_location_id = s.trip_location_id
    JOIN trip_list t ON t.trip_id = v.trip_id
    WHERE t.is_deleted = 0
    GROUP BY v.location_id
) a ON a.location_id = m.location_id;
