USE mytripdb;

ALTER TABLE country_list DROP CHECK chk_country_unlimited_visit_count;
ALTER TABLE location_list DROP CHECK chk_location_unlimited_visit_count;

START TRANSACTION;

-- Restore the approved legacy NULL for Korea Republic.
UPDATE country_list
SET visit_count = CASE
    WHEN country_id = 1 AND CAST(country_name AS BINARY) = 'Korea Republic' THEN NULL
    ELSE -1
END
WHERE unlimited_visit_yn = 'Y';
UPDATE location_list SET visit_count = -1 WHERE unlimited_visit_yn = 'Y';

COMMIT;

ALTER TABLE country_list DROP COLUMN unlimited_visit_yn;
ALTER TABLE location_list DROP COLUMN unlimited_visit_yn;
