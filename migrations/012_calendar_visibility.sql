-- Schema only. Apply once after 011.
ALTER TABLE trip_list
    ADD COLUMN calendar_visible_yn CHAR(1) NOT NULL DEFAULT 'Y',
    ADD CONSTRAINT chk_trip_calendar_visible
        CHECK (CAST(calendar_visible_yn AS BINARY) IN (_binary'Y', _binary'N'));
