CREATE TABLE trip_url (
    trip_url_id INT NOT NULL AUTO_INCREMENT,
    trip_id INT NOT NULL,
    title VARCHAR(150) NULL,
    url VARCHAR(2048) NOT NULL,
    platform VARCHAR(32) NOT NULL DEFAULT 'other',
    sort_order INT NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (trip_url_id),
    KEY idx_trip_url_order (trip_id, sort_order, trip_url_id),
    CONSTRAINT fk_url_trip FOREIGN KEY (trip_id)
        REFERENCES trip_list (trip_id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
