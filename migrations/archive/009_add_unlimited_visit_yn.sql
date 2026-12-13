USE mytripdb;

-- Run with a client that stops on the first error (mysql without --force).
-- The approved legacy NULL is Korea Republic (country_id = 1).
-- All other legacy NULLs and counts below -1 stop the migration.
CREATE TEMPORARY TABLE visit_count_migration_guard (
    unexpected_count BIGINT NOT NULL,
    CONSTRAINT chk_no_unmapped_visit_counts CHECK (unexpected_count = 0)
);

INSERT INTO visit_count_migration_guard (unexpected_count)
SELECT COUNT(*) FROM country_list
WHERE visit_count < -1
    OR (visit_count IS NULL
        AND NOT (country_id = 1 AND CAST(country_name AS BINARY) = 'Korea Republic'))
UNION ALL
SELECT COUNT(*) FROM location_list WHERE visit_count < -1 OR visit_count IS NULL;

DROP TEMPORARY TABLE visit_count_migration_guard;

ALTER TABLE country_list
    MODIFY COLUMN visit_count INT NULL DEFAULT 0,
    ADD COLUMN unlimited_visit_yn CHAR(1) NOT NULL DEFAULT 'N' AFTER visit_count;

ALTER TABLE location_list
    MODIFY COLUMN visit_count INT NULL DEFAULT 0,
    ADD COLUMN unlimited_visit_yn CHAR(1) NOT NULL DEFAULT 'N' AFTER visit_count;

START TRANSACTION;

UPDATE country_list
SET unlimited_visit_yn = 'Y', visit_count = NULL
WHERE visit_count = -1
    OR (visit_count IS NULL AND country_id = 1
        AND CAST(country_name AS BINARY) = 'Korea Republic');

UPDATE location_list
SET unlimited_visit_yn = 'Y', visit_count = NULL
WHERE visit_count = -1;

COMMIT;

ALTER TABLE country_list
    ADD CONSTRAINT chk_country_unlimited_visit_count CHECK (
        (CAST(unlimited_visit_yn AS BINARY) = 'Y' AND visit_count IS NULL)
        OR (CAST(unlimited_visit_yn AS BINARY) = 'N'
            AND visit_count IS NOT NULL AND visit_count >= 0)
    );

ALTER TABLE location_list
    ADD CONSTRAINT chk_location_unlimited_visit_count CHECK (
        (CAST(unlimited_visit_yn AS BINARY) = 'Y' AND visit_count IS NULL)
        OR (CAST(unlimited_visit_yn AS BINARY) = 'N'
            AND visit_count IS NOT NULL AND visit_count >= 0)
    );
