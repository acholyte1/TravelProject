-- 마이그레이션 사전 점검 (조회 전용, MySQL)
-- DBeaver에서 올바른 대상 DB를 선택하고 필요한 구역만 개별 실행한다.
-- A는 신규 설치, B는 기존 DB 또는 기준 스키마 생성 후 010/011/012/013 적용 전, D는 014 적용 전 점검이다.
-- 이 파일은 자동 승인/마이그레이션 도구가 아니다. 결과를 직접 확인하고 이상 시 중단한다.
-- 데이터 수정, DDL, 마이그레이션 재실행은 하지 않는다.

-- A. 신규 설치 전: 선택한 DB가 NULL이 아니고 객체 수가 모두 0이어야 한다.
SELECT DATABASE() AS target_database, VERSION() AS server_version;

SELECT COUNT(*) AS table_or_view_count
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = DATABASE();

SELECT COUNT(*) AS routine_count
FROM information_schema.ROUTINES
WHERE ROUTINE_SCHEMA = DATABASE();

SELECT COUNT(*) AS event_count
FROM information_schema.EVENTS
WHERE EVENT_SCHEMA = DATABASE();

-- B. 기존 DB 변경 전: A의 첫 SELECT로 대상 DB와 버전을 먼저 확인한다.
-- 아래 메타데이터 결과로 필수 테이블/컬럼, 타입, 정렬 규칙, 적용 상태를 확인한다.
-- 기준 스키마와 다른 구조이면 원인을 확인하기 전 변경하지 않는다.
SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE,
       COLUMN_DEFAULT, COLLATION_NAME
FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA = DATABASE()
  AND ((TABLE_NAME = 'country_list'
        AND COLUMN_NAME IN ('country_name', 'country_name_ko'))
       OR (TABLE_NAME = 'trip_list' AND COLUMN_NAME = 'is_deleted'))
ORDER BY TABLE_NAME, ORDINAL_POSITION;

-- B-1. 기존 국가명 UNIQUE 및 인덱스 이름 충돌 확인.
-- 복합 UNIQUE, 접두 인덱스, 표현식 인덱스도 구별할 수 있도록 전체 구성을 조회한다.
-- 두 이름 중 하나라도 이미 단일 컬럼 UNIQUE이거나 010의 인덱스명이 존재하면
-- 010을 그대로 실행하지 말고 실제 상태에 맞는 별도 변경안을 검토한다.
SELECT INDEX_NAME, NON_UNIQUE, SEQ_IN_INDEX, COLUMN_NAME, SUB_PART, EXPRESSION
FROM information_schema.STATISTICS
WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'country_list'
ORDER BY INDEX_NAME, SEQ_IN_INDEX;

-- B-2. 국가명 중복: 각 컬럼의 실제 정렬 규칙으로 GROUP BY 한다.
-- 두 결과 모두 0행이어야 한다. 한글명 NULL은 의도적으로 제외한다.
SELECT country_name, COUNT(*) AS duplicate_count
FROM country_list
GROUP BY country_name
HAVING COUNT(*) > 1;

SELECT country_name_ko, COUNT(*) AS duplicate_count
FROM country_list
WHERE country_name_ko IS NOT NULL
GROUP BY country_name_ko
HAVING COUNT(*) > 1;

-- 빈 문자열, 공백만 있는 값, 앞뒤 공백: 각 건수가 0인지 확인한다.
-- REGEXP_LIKE로 일반 공백과 탭/줄바꿈 등 공백 문자를 함께 점검한다.
SELECT
    COUNT(CASE WHEN CHAR_LENGTH(country_name) = 0 THEN 1 END) AS en_empty,
    COUNT(CASE WHEN REGEXP_LIKE(country_name, '^[[:space:]]+$') THEN 1 END) AS en_whitespace_only,
    COUNT(CASE WHEN REGEXP_LIKE(country_name, '^[[:space:]]|[[:space:]]$') THEN 1 END) AS en_edge_whitespace,
    COUNT(CASE WHEN CHAR_LENGTH(country_name_ko) = 0 THEN 1 END) AS ko_empty,
    COUNT(CASE WHEN REGEXP_LIKE(country_name_ko, '^[[:space:]]+$') THEN 1 END) AS ko_whitespace_only,
    COUNT(CASE WHEN REGEXP_LIKE(country_name_ko, '^[[:space:]]|[[:space:]]$') THEN 1 END) AS ko_edge_whitespace
FROM country_list;

-- B-3. 011 적용 상태 및 비정상 삭제 상태 확인.
SELECT tc.CONSTRAINT_NAME, tc.ENFORCED, cc.CHECK_CLAUSE
FROM information_schema.TABLE_CONSTRAINTS AS tc
JOIN information_schema.CHECK_CONSTRAINTS AS cc
  ON cc.CONSTRAINT_SCHEMA = tc.CONSTRAINT_SCHEMA
 AND cc.CONSTRAINT_NAME = tc.CONSTRAINT_NAME
WHERE tc.TABLE_SCHEMA = DATABASE()
  AND tc.TABLE_NAME = 'trip_list' AND tc.CONSTRAINT_TYPE = 'CHECK';

SELECT
    COUNT(CASE WHEN is_deleted IS NULL THEN 1 END) AS null_count,
    COUNT(CASE WHEN is_deleted NOT IN (0, 1) THEN 1 END) AS invalid_count
FROM trip_list;

-- 이미 010/011/012/013이 적용된 DB는 재실행하지 않는다.
-- 결과가 예상과 다르면 백업 및 별도 승인 후 변경안을 마련한다.

-- B-4. 012 적용 전 두 메타데이터 조회는 각각 0행이어야 한다.
SELECT DATABASE() AS target_schema, COUNT(*) AS trip_count FROM trip_list;
SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT
FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'trip_list'
  AND COLUMN_NAME = 'calendar_visible_yn';
SELECT TABLE_NAME, CONSTRAINT_NAME
FROM information_schema.TABLE_CONSTRAINTS
WHERE CONSTRAINT_SCHEMA = DATABASE() AND CONSTRAINT_NAME = 'chk_trip_calendar_visible';

-- 백업 및 복원 확인 후 공통 012만 실행한다. 신규 설치는 개인 이관을 생략한다.

-- B-5. 012 완료 후 013 적용 직전 대상 DB 확인. 두 번째 조회는 0행이어야 한다.
-- 테이블 또는 뷰가 하나라도 있으면 중단한다. 부분 적용 시 docs/database.md의 복구 절차를 따른다.
SELECT DATABASE() AS target_schema;
SELECT TABLE_NAME, TABLE_TYPE
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = DATABASE()
  AND TABLE_NAME IN ('country_visit_count_view', 'location_visit_count_view')
ORDER BY TABLE_NAME;

-- 세 번째 조회도 0행이어야 한다. 011 또는 012의 컬럼 속성이나 활성 CHECK가 누락되면
-- 013 적용을 중단하고 해당 마이그레이션과 SHOW CREATE TABLE trip_list 결과를 대조한다.
SELECT required.migration_no, required.column_name, required.check_name
FROM (
    SELECT '011' AS migration_no, 'is_deleted' AS column_name,
           'int' AS data_type, '0' AS expected_default, 'chk_trip_list_is_deleted' AS check_name
    UNION ALL
    SELECT '012', 'calendar_visible_yn', 'char', 'Y', 'chk_trip_calendar_visible'
) AS required
LEFT JOIN information_schema.COLUMNS AS c
  ON c.TABLE_SCHEMA = DATABASE() AND c.TABLE_NAME = 'trip_list'
 AND c.COLUMN_NAME = required.column_name AND c.DATA_TYPE = required.data_type
 AND c.IS_NULLABLE = 'NO'
 AND CAST(c.COLUMN_DEFAULT AS BINARY) = CAST(required.expected_default AS BINARY)
 AND (required.migration_no = '011' OR c.CHARACTER_MAXIMUM_LENGTH = 1)
LEFT JOIN information_schema.TABLE_CONSTRAINTS AS tc
  ON tc.TABLE_SCHEMA = DATABASE() AND tc.TABLE_NAME = 'trip_list'
 AND tc.CONSTRAINT_TYPE = 'CHECK' AND tc.CONSTRAINT_NAME = required.check_name
 AND tc.ENFORCED = 'YES'
WHERE c.COLUMN_NAME IS NULL OR tc.CONSTRAINT_NAME IS NULL
ORDER BY required.migration_no;

-- C. 개인 DB 최초 이관 당시의 조회 이력. 2026-12-15 이관 완료.
-- 아래 조회는 참고용이며 실제 DB 이관을 다시 진행하는 근거로 사용하지 않는다.
-- 전체가 Y이고 아래 대상이 ID 1, 인생, 삭제 상태 0, 표시 Y 한 건인지 확인한다.
-- 예상과 다르거나 이관 이력이 불명확하면 중단한다. 이관 SQL 재실행 금지.
SELECT DATABASE() AS target_schema, calendar_visible_yn, COUNT(*) AS trip_count
FROM trip_list GROUP BY calendar_visible_yn;
SELECT trip_id, trip_name, is_deleted, calendar_visible_yn FROM trip_list
WHERE trip_id = 1 OR TRIM(trip_name) = '인생';
-- 당시 이관 SQL은 scripts/archive/once_hide_life_trip.sql에 보관했다. 실제 DB 재실행 금지.

-- D. 014 전용. 013 뷰 2개, 평가 뷰 0개인지 확인한다.
SELECT TABLE_NAME, TABLE_TYPE FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE()
AND TABLE_NAME IN ('country_visit_count_view','location_visit_count_view',
                   'country_score_view','location_score_view');
-- 기존 PK와 FK용 단일 일반 인덱스 외 추가 인덱스가 있으면 중단하고 검토한다.
SHOW CREATE TABLE trip_country_score;
SHOW INDEX FROM trip_country_score;
-- 아래 위반 결과는 0행이어야 한다.
SELECT trip_country_id, COUNT(*) AS rows_found, COUNT(country_score) AS rated,
       MIN(country_score) AS lowest, MAX(country_score) AS highest
FROM trip_country_score
GROUP BY trip_country_id
HAVING COUNT(*) > 1 OR COUNT(country_score) < COUNT(*) OR MIN(country_score) < 1 OR MAX(country_score) > 10;
SHOW CREATE TABLE trip_location_score;
SHOW INDEX FROM trip_location_score;
-- 아래 위반 결과는 0행이어야 한다.
SELECT trip_location_id, COUNT(*) AS rows_found, COUNT(location_score) AS rated,
       MIN(location_score) AS lowest, MAX(location_score) AS highest
FROM trip_location_score
GROUP BY trip_location_id
HAVING COUNT(*) > 1 OR COUNT(location_score) < COUNT(*) OR MIN(location_score) < 1 OR MAX(location_score) > 10;

-- 고아 평가 확인. 두 결과 모두 0행이어야 한다. FK 재생성 전에도 확인한다.
SELECT s.country_score_id, s.trip_country_id
FROM trip_country_score s
LEFT JOIN trip_country_list v ON v.trip_country_id = s.trip_country_id
WHERE v.trip_country_id IS NULL;
SELECT s.location_score_id, s.trip_location_id
FROM trip_location_score s
LEFT JOIN trip_location_list v ON v.trip_location_id = s.trip_location_id
WHERE v.trip_location_id IS NULL;

-- E. 015 방문 도시 순서 (014 적용 후)
SELECT DATABASE();
SELECT TABLE_NAME FROM information_schema.VIEWS
WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME IN ('country_score_view', 'location_score_view');
SHOW CREATE TABLE trip_location_list;
SHOW COLUMNS FROM trip_location_list LIKE 'sort_order';

-- F. 016 방문 도시 메모와 외부 링크 (015 적용 후)
SELECT DATABASE();
SHOW CREATE TABLE trip_location_list;
SHOW COLUMNS FROM trip_location_list WHERE Field IN ('trip_location_id', 'sort_order', 'memo');
SELECT TABLE_NAME FROM information_schema.TABLES
WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'trip_location_url';
SELECT CONSTRAINT_NAME FROM information_schema.REFERENTIAL_CONSTRAINTS
WHERE CONSTRAINT_SCHEMA = DATABASE() AND CONSTRAINT_NAME = 'fk_url_trip_location';
