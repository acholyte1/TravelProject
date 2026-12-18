DROP VIEW IF EXISTS location_score_view, country_score_view;

ALTER TABLE trip_country_score
    DROP FOREIGN KEY fk_country_score_trip_country,
    DROP INDEX uq_trip_country_score_visit,
    DROP CHECK chk_country_score_range,
    MODIFY country_score INT DEFAULT NULL,
    ADD INDEX fk_country_score_trip_country (trip_country_id);
ALTER TABLE trip_country_score
    ADD CONSTRAINT fk_country_score_trip_country FOREIGN KEY (trip_country_id) REFERENCES trip_country_list (trip_country_id);

ALTER TABLE trip_location_score
    DROP FOREIGN KEY fk_location_score_trip_location,
    DROP INDEX uq_trip_location_score_visit,
    DROP CHECK chk_location_score_range,
    MODIFY location_score INT DEFAULT NULL,
    ADD INDEX fk_location_score_trip_location (trip_location_id);
ALTER TABLE trip_location_score
    ADD CONSTRAINT fk_location_score_trip_location FOREIGN KEY (trip_location_id) REFERENCES trip_location_list (trip_location_id);
