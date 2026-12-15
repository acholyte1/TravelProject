-- Check the legacy row and back up before applying. Empty installs update zero rows.
ALTER TABLE trip_list
    ADD COLUMN calendar_visible_yn CHAR(1) NOT NULL DEFAULT 'Y',
    ADD CONSTRAINT chk_trip_calendar_visible
        CHECK (CAST(calendar_visible_yn AS BINARY) IN (_binary'Y', _binary'N'));

UPDATE trip_list SET calendar_visible_yn = 'N'
WHERE trip_id = 1 AND is_deleted = 0 AND TRIM(trip_name) = '인생';
