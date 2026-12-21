ALTER TABLE trip_location_list ADD COLUMN memo TEXT NULL;

CREATE TABLE trip_location_url (
    trip_location_url_id INT NOT NULL AUTO_INCREMENT,
    trip_location_id INT NOT NULL,
    visit_date DATE NULL,
    title VARCHAR(150) NULL,
    url VARCHAR(2048) NOT NULL,
    platform VARCHAR(32) NOT NULL DEFAULT 'other',
    sort_order INT NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (trip_location_url_id),
    KEY idx_visit_url_order (trip_location_id, sort_order, trip_location_url_id),
    CONSTRAINT fk_url_trip_location FOREIGN KEY (trip_location_id)
        REFERENCES trip_location_list (trip_location_id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
