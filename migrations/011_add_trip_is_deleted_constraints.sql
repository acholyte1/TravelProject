-- Select the target database and verify there are no NULL or out-of-range values.
ALTER TABLE trip_list
    MODIFY COLUMN is_deleted INT NOT NULL DEFAULT 0,
    ADD CONSTRAINT chk_trip_list_is_deleted CHECK (is_deleted IN (0, 1));

-- Recovery after a successful apply, if needed:
-- ALTER TABLE trip_list
--     DROP CHECK chk_trip_list_is_deleted,
--     MODIFY COLUMN is_deleted INT NULL DEFAULT 0;
