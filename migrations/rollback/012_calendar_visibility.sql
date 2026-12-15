-- Back up visibility choices first. Dropping the column discards them.
ALTER TABLE trip_list
    DROP CHECK chk_trip_calendar_visible,
    DROP COLUMN calendar_visible_yn;
