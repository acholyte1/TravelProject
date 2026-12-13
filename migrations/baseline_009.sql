-- Empty baseline matching mytripdb before 010 and 011.
-- Select an empty target database before running. Then run 010 followed by 011.
-- The installing account becomes the view definer.

CREATE TABLE `region_list` (
  `region_id` int NOT NULL,
  `region_name` varchar(100) NOT NULL,
  `region_name_ko` varchar(100) NOT NULL,
  PRIMARY KEY (`region_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `country_list` (
  `country_id` int NOT NULL AUTO_INCREMENT,
  `country_name` varchar(100) NOT NULL,
  `country_name_ko` varchar(100) DEFAULT NULL,
  `visit_status` enum('TRIP','STAY','WANT') DEFAULT NULL,
  `visit_count` int DEFAULT '0',
  `unlimited_visit_yn` char(1) NOT NULL DEFAULT 'N',
  `region_id` int DEFAULT NULL,
  PRIMARY KEY (`country_id`),
  KEY `fk_country_region` (`region_id`),
  CONSTRAINT `fk_country_region` FOREIGN KEY (`region_id`) REFERENCES `region_list` (`region_id`),
  CONSTRAINT `chk_country_unlimited_visit_count` CHECK ((((cast(`unlimited_visit_yn` as char charset binary) = _utf8mb4'Y') and (`visit_count` is null)) or ((cast(`unlimited_visit_yn` as char charset binary) = _utf8mb4'N') and (`visit_count` is not null) and (`visit_count` >= 0))))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `location_list` (
  `location_id` int NOT NULL AUTO_INCREMENT,
  `country_id` int NOT NULL,
  `location_name` varchar(100) NOT NULL,
  `location_name_ko` varchar(100) DEFAULT NULL,
  `visit_status` enum('TRIP','STAY','WANT') DEFAULT NULL,
  `visit_count` int DEFAULT '0',
  `unlimited_visit_yn` char(1) NOT NULL DEFAULT 'N',
  `region_id` int DEFAULT NULL,
  PRIMARY KEY (`location_id`),
  KEY `fk_location_country` (`country_id`),
  KEY `fk_location_region` (`region_id`),
  CONSTRAINT `fk_location_country` FOREIGN KEY (`country_id`) REFERENCES `country_list` (`country_id`),
  CONSTRAINT `fk_location_region` FOREIGN KEY (`region_id`) REFERENCES `region_list` (`region_id`),
  CONSTRAINT `chk_location_unlimited_visit_count` CHECK ((((cast(`unlimited_visit_yn` as char charset binary) = _utf8mb4'Y') and (`visit_count` is null)) or ((cast(`unlimited_visit_yn` as char charset binary) = _utf8mb4'N') and (`visit_count` is not null) and (`visit_count` >= 0))))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `trip_list` (
  `trip_id` int NOT NULL AUTO_INCREMENT,
  `trip_name` varchar(100) NOT NULL,
  `trip_memo` text,
  `in_date` date DEFAULT NULL,
  `out_date` date DEFAULT NULL,
  `stayed_day` int DEFAULT NULL,
  `is_deleted` int DEFAULT '0',
  PRIMARY KEY (`trip_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `trip_country_list` (
  `trip_country_id` int NOT NULL AUTO_INCREMENT,
  `trip_id` int NOT NULL,
  `country_id` int NOT NULL,
  `in_date` date DEFAULT NULL,
  `out_date` date DEFAULT NULL,
  `stayed_day` int DEFAULT NULL,
  PRIMARY KEY (`trip_country_id`),
  KEY `fk_trip_country_country` (`country_id`),
  KEY `fk_trip_country_trip` (`trip_id`),
  CONSTRAINT `fk_trip_country_country` FOREIGN KEY (`country_id`) REFERENCES `country_list` (`country_id`),
  CONSTRAINT `fk_trip_country_trip` FOREIGN KEY (`trip_id`) REFERENCES `trip_list` (`trip_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `trip_location_list` (
  `trip_location_id` int NOT NULL AUTO_INCREMENT,
  `trip_id` int NOT NULL,
  `country_id` int NOT NULL,
  `location_id` int NOT NULL,
  `location_in` date DEFAULT NULL,
  `location_out` date DEFAULT NULL,
  `stayed_day` int DEFAULT NULL,
  PRIMARY KEY (`trip_location_id`),
  KEY `fk_trip_location_country` (`country_id`),
  KEY `fk_trip_location_location` (`location_id`),
  KEY `fk_trip_location_trip` (`trip_id`),
  CONSTRAINT `fk_trip_location_country` FOREIGN KEY (`country_id`) REFERENCES `country_list` (`country_id`),
  CONSTRAINT `fk_trip_location_location` FOREIGN KEY (`location_id`) REFERENCES `location_list` (`location_id`),
  CONSTRAINT `fk_trip_location_trip` FOREIGN KEY (`trip_id`) REFERENCES `trip_list` (`trip_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `trip_country_score` (
  `country_score_id` int NOT NULL AUTO_INCREMENT,
  `trip_country_id` int NOT NULL,
  `country_score` int DEFAULT NULL,
  PRIMARY KEY (`country_score_id`),
  KEY `fk_country_score_trip_country` (`trip_country_id`),
  CONSTRAINT `fk_country_score_trip_country` FOREIGN KEY (`trip_country_id`) REFERENCES `trip_country_list` (`trip_country_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `trip_location_score` (
  `location_score_id` int NOT NULL AUTO_INCREMENT,
  `trip_location_id` int NOT NULL,
  `location_score` int DEFAULT NULL,
  PRIMARY KEY (`location_score_id`),
  KEY `fk_location_score_trip_location` (`trip_location_id`),
  CONSTRAINT `fk_location_score_trip_location` FOREIGN KEY (`trip_location_id`) REFERENCES `trip_location_list` (`trip_location_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE ALGORITHM=UNDEFINED SQL SECURITY DEFINER VIEW `country_region_view` AS select `c`.`country_id` AS `country_id`,`c`.`country_name` AS `country_name`,`c`.`country_name_ko` AS `country_name_ko`,`c`.`visit_status` AS `visit_status`,`c`.`visit_count` AS `visit_count`,`r`.`region_id` AS `region_id`,`r`.`region_name` AS `region_name`,`r`.`region_name_ko` AS `region_name_ko` from (`country_list` `c` left join `region_list` `r` on((`c`.`region_id` = `r`.`region_id`)));
