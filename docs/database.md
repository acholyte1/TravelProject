# 데이터베이스 구조

## 개요

- 데이터베이스: `mytripdb`
- DBMS: MySQL
- 지원 대상: MySQL (CHECK 강제 적용 최소 8.0.16). MariaDB는 지원 대상이 아니다.
- 검증 환경: MySQL 9.7.0 (Codex 실제 DB 및 별도 DB 검증 보고), MySQL 8.0.46 (Claude 합성 데이터 독립 검증 보고). 최소 버전 자체에서 전체 설치를 검증한 것은 아니다.
- 기준 파일: [baseline_009.sql](../migrations/baseline_009.sql) + [010](../migrations/010_add_country_name_unique.sql) + [011](../migrations/011_add_trip_is_deleted_constraints.sql) + [012](../migrations/012_calendar_visibility.sql) + [013](../migrations/013_visit_count_views.sql) + [014](../migrations/014_visit_scores.sql) + [015](../migrations/015_city_order.sql) + [016](../migrations/016_visit_details.sql)
- 테이블: 9개
- 문자 집합 및 정렬 규칙: `utf8mb4`, `utf8mb4_0900_ai_ci`
- 뷰: 012 기준 1개, 013 적용 후 3개, 014 적용 후 5개

## `region_list`

지역 정보를 관리한다.

| 컬럼 | 타입 | NULL | 키/제약 | 기본값 |
| --- | --- | --- | --- | --- |
| `region_id` | `INT` | 불가 | PK | - |
| `region_name` | `VARCHAR(100)` | 불가 | - | - |
| `region_name_ko` | `VARCHAR(100)` | 불가 | - | - |

지역은 고정 마스터로 관리하며 ID는 자동 증가하지 않는다.

## `country_list`

국가와 방문 상태를 관리한다.

| 컬럼 | 타입 | NULL | 키/제약 | 기본값 |
| --- | --- | --- | --- | --- |
| `country_id` | `INT` | 불가 | PK, AUTO_INCREMENT | - |
| `country_name` | `VARCHAR(100)` | 불가 | `uq_country_list_country_name` (UNIQUE) | - |
| `country_name_ko` | `VARCHAR(100)` | 가능 | `uq_country_list_country_name_ko` (UNIQUE) | `NULL` |
| `visit_status` | `ENUM('TRIP','STAY','WANT')` | 가능 | - | `NULL` |
| `visit_count` | `INT` | 가능 | `chk_country_unlimited_visit_count` (009) | `0` |
| `unlimited_visit_yn` (009) | `CHAR(1)` | 불가 | `chk_country_unlimited_visit_count` | `'N'` |
| `region_id` | `INT` | 가능 | FK -> `region_list.region_id` | `NULL` |

애플리케이션은 국가 등록·수정 시 영문·한글 이름의 앞뒤 공백을 제거하고, 비어 있는 한글 이름은 NULL로 저장한다. 이 입력 정규화는 기존 앱 로직이며 010 SQL은 데이터를 정리하지 않고 UNIQUE만 추가한다. 010 적용 후 영문 및 한글 국가명은 각각 독립적으로 유일해야 한다. 한글명은 여러 행에서 `NULL`을 허용하며 빈 문자열은 `NULL`과 다르다. 문자열 동등성은 컬럼의 정렬 규칙을 따른다. 기존 003은 보관 이력이며 현재 DB에는 010이 적용되어 있다.

## `location_list`

국가에 속한 도시 또는 여행지 정보를 관리한다.

| 컬럼 | 타입 | NULL | 키/제약 | 기본값 |
| --- | --- | --- | --- | --- |
| `location_id` | `INT` | 불가 | PK, AUTO_INCREMENT | - |
| `country_id` | `INT` | 불가 | FK -> `country_list.country_id` | - |
| `location_name` | `VARCHAR(100)` | 불가 | - | - |
| `location_name_ko` | `VARCHAR(100)` | 가능 | - | `NULL` |
| `visit_status` | `ENUM('TRIP','STAY','WANT')` | 가능 | - | `NULL` |
| `visit_count` | `INT` | 가능 | `chk_location_unlimited_visit_count` (009) | `0` |
| `unlimited_visit_yn` (009) | `CHAR(1)` | 불가 | `chk_location_unlimited_visit_count` | `'N'` |
| `region_id` | `INT` | 가능 | FK -> `region_list.region_id` | `NULL` |

## `trip_list`

여행의 전체 기간과 삭제 상태를 관리한다.

| 컬럼 | 타입 | NULL | 키/제약 | 기본값 |
| --- | --- | --- | --- | --- |
| `trip_id` | `INT` | 불가 | PK, AUTO_INCREMENT | - |
| `trip_name` | `VARCHAR(100)` | 불가 | - | - |
| `trip_memo` | `TEXT` | 가능 | - | `NULL` |
| `in_date` | `DATE` | 가능 | - | `NULL` |
| `out_date` | `DATE` | 가능 | - | `NULL` |
| `stayed_day` | `INT` | 가능 | - | `NULL` |
| `is_deleted` | `INT` | 불가 | `chk_trip_list_is_deleted` | `0` |
| `calendar_visible_yn` | `CHAR(1)` | 불가 | `chk_trip_calendar_visible` (대문자 Y/N, 이진 비교) | `Y` |

011 적용 후 삭제 상태는 0(정상) 또는 1(삭제)만 허용한다. 삭제는 행을 제거하지 않고 상태를 변경하는 방식이다.

## `trip_country_list`

여행과 방문 국가를 연결하고 국가별 체류 기간을 관리한다.

| 컬럼 | 타입 | NULL | 키/제약 | 기본값 |
| --- | --- | --- | --- | --- |
| `trip_country_id` | `INT` | 불가 | PK, AUTO_INCREMENT | - |
| `trip_id` | `INT` | 불가 | FK -> `trip_list.trip_id` | - |
| `country_id` | `INT` | 불가 | FK -> `country_list.country_id` | - |
| `in_date` | `DATE` | 가능 | - | `NULL` |
| `out_date` | `DATE` | 가능 | - | `NULL` |
| `stayed_day` | `INT` | 가능 | - | `NULL` |

## `trip_location_list`

여행과 방문 도시 또는 여행지를 연결하고 장소별 체류 기간을 관리한다.

| 컬럼 | 타입 | NULL | 키/제약 | 기본값 |
| --- | --- | --- | --- | --- |
| `trip_location_id` | `INT` | 불가 | PK, AUTO_INCREMENT | - |
| `trip_id` | `INT` | 불가 | FK -> `trip_list.trip_id` | - |
| `country_id` | `INT` | 불가 | FK -> `country_list.country_id` | - |
| `location_id` | `INT` | 불가 | FK -> `location_list.location_id` | - |
| `location_in` | `DATE` | 가능 | - | `NULL` |
| `location_out` | `DATE` | 가능 | - | `NULL` |
| `stayed_day` | `INT` | 가능 | - | `NULL` |
| `sort_order` | `INT UNSIGNED` | 가능 | 같은 시작일 내 표시 순위 | `NULL` |
| `memo` | `TEXT` | 가능 | 방문별 메모 | `NULL` |

## `trip_location_url`

| 컬럼 | 타입 | NULL | 키/제약 | 기본값 |
| --- | --- | --- | --- | --- |
| `trip_location_url_id` | `INT` | 불가 | PK, AUTO_INCREMENT | - |
| `trip_location_id` | `INT` | 불가 | FK, ON DELETE/UPDATE CASCADE | - |
| `title` | `VARCHAR(150)` | 가능 | - | `NULL` |
| `url` | `VARCHAR(2048)` | 불가 | HTTP/HTTPS | - |
| `visit_date` | `DATE` | 가능 | 실제 여행 날짜 | `NULL` |
| `platform` | `VARCHAR(32)` | 불가 | blog, instagram, youtube, map, other | other |
| `sort_order` | `INT` | 불가 | 방문 내 표시 순서 | 0 |
| `created_at` | `DATETIME` | 불가 | - | CURRENT_TIMESTAMP |
| `updated_at` | `DATETIME` | 불가 | ON UPDATE CURRENT_TIMESTAMP | CURRENT_TIMESTAMP |

## `trip_country_score`

여행에서 방문한 국가의 점수를 관리한다.

| 컬럼 | 타입 | NULL | 키/제약 | 기본값 |
| --- | --- | --- | --- | --- |
| `country_score_id` | `INT` | 불가 | PK, AUTO_INCREMENT | - |
| `trip_country_id` | `INT` | 불가 | UNIQUE, FK -> `trip_country_list.trip_country_id` ON DELETE CASCADE | - |
| `country_score` | `INT` | 불가 | CHECK 1~10 | - |

## `trip_location_score`

여행에서 방문한 도시 또는 여행지의 점수를 관리한다.

| 컬럼 | 타입 | NULL | 키/제약 | 기본값 |
| --- | --- | --- | --- | --- |
| `location_score_id` | `INT` | 불가 | PK, AUTO_INCREMENT | - |
| `trip_location_id` | `INT` | 불가 | UNIQUE, FK -> `trip_location_list.trip_location_id` ON DELETE CASCADE | - |
| `location_score` | `INT` | 불가 | CHECK 1~10 | - |

## 키 및 인덱스

기본 키는 9개이며 지역 ID를 제외한 8개는 자동 증가한다. 010 적용 후 별도 UNIQUE 인덱스는 국가명 2개이다. 013까지 외래 키 10개에는 각각 동일 이름의 비고유 단일 컬럼 보조 인덱스가 있으며 삭제 및 갱신 참조 동작은 모두 `NO ACTION`이다.

| 외래 키 및 인덱스 | 참조 관계 |
| --- | --- |
| `fk_country_region` | country_list.region_id → region_list.region_id |
| `fk_location_country` | location_list.country_id → country_list.country_id |
| `fk_location_region` | location_list.region_id → region_list.region_id |
| `fk_trip_country_country` | trip_country_list.country_id → country_list.country_id |
| `fk_trip_country_trip` | trip_country_list.trip_id → trip_list.trip_id |
| `fk_trip_location_country` | trip_location_list.country_id → country_list.country_id |
| `fk_trip_location_location` | trip_location_list.location_id → location_list.location_id |
| `fk_trip_location_trip` | trip_location_list.trip_id → trip_list.trip_id |
| `fk_country_score_trip_country` | trip_country_score.trip_country_id → trip_country_list.trip_country_id |
| `fk_url_trip_location` | trip_location_url.trip_location_id → trip_location_list.trip_location_id |
| `fk_location_score_trip_location` | trip_location_score.trip_location_id → trip_location_list.trip_location_id |

CHECK 제약은 국가 및 도시의 방문 횟수 2개, 여행 삭제 상태 1개, 만년달력 표시 여부 1개로 012 적용 후 총 4개이다. 014에서 점수 CHECK 2개가 추가된다. 평가 FK 2개는 기존 일반 인덱스를 방문 ID UNIQUE 인덱스로 교체하고 삭제 시 CASCADE를 사용한다.

## `country_region_view`

국가 목록 화면에서 국가와 지역 정보를 함께 조회하기 위한 뷰다.

| 출력 컬럼 | 원본 |
| --- | --- |
| `country_id` | `country_list.country_id` |
| `country_name` | `country_list.country_name` |
| `country_name_ko` | `country_list.country_name_ko` |
| `visit_status` | `country_list.visit_status` |
| `visit_count` | `country_list.visit_count` |
| `region_id` | `region_list.region_id` |
| `region_name` | `region_list.region_name` |
| `region_name_ko` | `region_list.region_name_ko` |

`country_list`와 `region_list`는 `c.region_id = r.region_id` 조건의 `LEFT JOIN`으로 연결된다. 권역이 없는 국가도 조회되며 권역 관련 세 컬럼은 NULL이다. 뷰는 `ALGORITHM=UNDEFINED`, `SQL SECURITY DEFINER`로 생성된다. 신규 설치 시 설치 계정이 정의자가 되므로 필요한 권한과 계정 유지 여부를 확인한다. `unlimited_visit_yn`은 뷰에 포함하지 않고 기존 애플리케이션의 상관 서브쿼리로 조회한다.

## 마이그레이션 상태

다음 표는 2026-12-12 실제 DB 조사 및 이후 010·011 적용 보고 기준이다. 현재 구조에 반영되어 있다는 사실과 과거 SQL 파일 전체 실행 증거는 구분한다.

| 번호 | 변경 내용 | 현재 반영 상태 | 실행 이력 근거 |
| --- | --- | --- | --- |
| 000 | 초기 구조 | 일부 구조 차이, 보관 이력 | 작성 기록, 실행 미확인 |
| 001 | 여행 ID 자동 증가 | 반영 | 2026-06-10 수동 적용 문서 기록 |
| 002 | 방문 상태 ENUM | 반영 | 실행 미확인 |
| 003 | 영문 국가명 공백 정리 및 UNIQUE | 기존 DB에서 UNIQUE 미반영 확인 후 010으로 제약 보완 | 기존 003 실행 미확인 |
| 004 | 여행 이름과 메모 | 반영 | 실행 미확인 |
| 005 | 여행 도시 체류 일수 | 반영 | 실행 미확인 |
| 006 | 한글 지역명 | 반영 | 실행 미확인 |
| 007 | 한글 국가명 및 뷰 | 반영 | 실행 미확인 |
| 008 | 한글 도시명 | 반영 | 실행 미확인 |
| 009 | 무제한 방문 여부 및 CHECK | 반영 | 2026-12-10 적용 기록 및 DDL 4건 로그 확인, 파일 전체 실행 미확인 |
| 010 | 영문·한글 국가명 UNIQUE | 적용 및 검증 완료 | Codex 적용·검증 보고 |
| 011 | 삭제 상태 NOT NULL 및 CHECK | 적용 및 검증 완료 | Codex 적용·검증 보고 |
| 012 | 여행별 만년달력 표시 | 적용 및 검증 완료 (2026-12-15 21:47 KST) | Codex 실제 MySQL 9.7.0 DB 적용 보고, 별도 개인 이관 완료 |
| 013 | 국가·도시 방문 횟수 집계 뷰 | 개인 DB 적용 | 2026-12-18 mytripdb 집계 대조 완료 |

별도 실행 이력 테이블은 현재 없다. 이후 변경은 번호, 적용일, 대상 DB 및 검증 결과를 간단히 기록한다. 파일 체크섬은 필요할 때 추가로 보관한다.

## 신규 설치 및 기존 DB 변경 절차

- 사전 점검: [check_migration_readiness.sql](../scripts/check_migration_readiness.sql)의 신규 설치(A) 또는 기존 DB 변경(B) 구역을 개별 실행한다. 조회 전용이며 자동으로 적용을 승인하거나 중단하는 도구는 아니다. 대상 DB와 권한을 확인하고 결과가 예상과 다르면 변경을 중단한다.
- 신규 설치: 비어 있는 대상 DB(테이블·뷰 등 객체 없음)를 선택한 뒤 `baseline_009.sql → 010_add_country_name_unique.sql → 011_add_trip_is_deleted_constraints.sql → 012_calendar_visibility.sql → 013_visit_count_views.sql` 순서로 실행한다. 기준 스키마에는 010~013 변경분이 포함되지 않는다. 향후 추가되는 마이그레이션은 번호 순서대로 적용한다.
- 기준 스키마는 구조만 생성한다. 지역 마스터 및 개인 여행 데이터는 포함하지 않는다. 지역 사용 전 승인된 지역 ID·영문명·한글명을 직접 등록하거나 기존 백업에서 복원한다. ID는 직접 지정한다. 기존 데이터 복원 시에는 백업의 스키마 및 마이그레이션 상태를 먼저 확인하여 중복 생성하지 않는다.
- 기존 DB: 적용 상태와 데이터를 확인하고 백업한 뒤 아직 반영되지 않은 변경만 실행한다. 현재 로컬 mytripdb에는 010·011이 이미 적용되었으므로 재실행하지 않는다. 보관된 [000~009](../migrations/archive/)는 과거 이력이며 신규 설치에 일괄 실행하지 않는다. 기존 000에 004·005 컬럼이 이미 포함되어 순차 재생 시 중복 컬럼 오류가 발생한다. 001 파일 주석의 이동 전 경로는 원본 보존을 위해 수정하지 않았다.
- 010 적용 전 실제 정렬 규칙 기준으로 두 국가명 컬럼의 중복, 공백 및 빈 문자열을 확인한다. 003 적용 DB 또는 기존 000 기반 DB처럼 이미 국가명 단일 컬럼 UNIQUE가 있거나 010 인덱스 이름이 사용 중인 경우 010을 그대로 실행하지 않는다. 현재 제약을 확인하고 별도 변경안을 검토한다. 011 적용 전 NULL 및 0·1 이외 값을 확인한다. 이상 데이터는 임의 변경하지 않는다.
- 012 적용 전 앱의 쓰기를 중지한다. 백업 및 복원 검증을 마친 뒤 [사전 점검](../scripts/check_migration_readiness.sql) B-4에서 대상 DB와 컬럼·제약 미존재를 확인한다. 2026-12-15 개인 DB 조사 당시 여행은 전체 7건이며, 결과가 달라지면 적용을 멈추고 다시 확인한다.
- 저장소 밖의 접근 제한 폴더에서 `mysqldump -u USER -p --single-transaction --no-tablespaces --result-file=before_012.sql mytripdb`로 백업한다. 새 빈 검증 DB를 선택한 MySQL 클라이언트에서 `SOURCE before_012.sql`로 복원하고 테이블·뷰 및 행 수를 원본과 대조한다.
- 공통 012는 스키마 변경만 수행하며 기존 여행 전체의 표시 설정은 Y가 된다. 오류 발생 시 중단하는 모드로 한 번만 실행한다. 신규 설치는 개인 데이터 이관을 생략하고 B-5 점검 후 013으로 진행한다.
- 다음 세 항목은 2026-12-15 완료한 개인 DB 이관의 이력이다. 실제 DB에서 재실행하지 않는다.
- 기존 개인 DB만 대상으로, 012 적용 직후 사전 점검 C에서 전체 Y(조사 기준 7건), ID 1의 ‘인생’ 한 건(삭제 상태 0, 표시 Y)을 확인한다. 예상과 다르거나 이관 이력이 불명확하면 중단한다.
- [일회성 개인 데이터 이관 SQL 보관본](../scripts/archive/once_hide_life_trip.sql)은 동일 세션에서 단계별로 실행한다. 트랜잭션 시작 및 대상 행 잠금 조회 → 대상 확인 → UPDATE와 바로 다음 ROW_COUNT() 조회 → 영향 행 수 1 및 표시 N 확인 후 수동 COMMIT 순서이다. 결과가 예상과 다르면 ROLLBACK한다. 일괄 실행 및 재실행 금지. 재실행하면 나중에 사용자가 Y로 변경한 설정을 덮어쓸 수 있다.
- 이관 후 `SELECT calendar_visible_yn, COUNT(*) FROM trip_list GROUP BY calendar_visible_yn` 및 `SELECT trip_id FROM trip_list WHERE calendar_visible_yn='N'`으로 Y 6건, N 1건(ID 1)을 확인한다(기존 조사 기준). 이후 앱을 새 버전으로 실행하고 만년달력과 여행 등록·수정을 확인한다. 이후 표시 여부는 여행 이름과 무관하게 설정값만 사용한다.
- 실제 적용 결과(Codex 보고): 2026-12-15 21:47 KST, MySQL 9.7.0, 백업·복원 데이터 일치, 동일 PyMySQL 방식 리허설 통과, 영향 행 1건 및 COMMIT·트랜잭션 종료 확인. 기존 여행 7건(Y 6/N 1), 테이블 8개, 뷰 1개, CHECK 4개 및 기존 데이터 보존 확인. 조회 전용 HTTP 스모크 16건 성공, 사용자 실사용 QA 6항목 완료. 백업 파일은 저장소 외부에 보관한다.
- [012 롤백](../migrations/rollback/012_calendar_visibility.sql)은 표시 설정을 모두 삭제한다. 최신 설정을 백업하고 이전 앱 버전과 함께 되돌린다. 010까지 되돌릴 때는 적용된 최신 번호부터 역순으로 진행한다.
- MySQL DDL은 암시적으로 커밋된다. 오류 발생 시 후속 적용을 중단하고 현재 스키마를 확인한다. 역변경 SQL은 010·011 파일 주석에 있다. 둘 다 적용한 상태에서 되돌릴 경우 011 → 010 순서로 진행한다. 전체 복원은 백업을 별도 DB에 복원·검증한 후 수행한다. 백업에는 개인 데이터가 있으므로 Git에 올리지 않는다.

Codex 보고 기준으로 별도 DB에서 신규 설치와 백업 복원 후 업그레이드의 최종 스키마 일치, 역변경, 기존 8개 테이블의 행과 뷰 결과 보존 및 자동화 테스트 68건 통과가 확인되었다. 문서 작성자가 독립적으로 DB를 재실행한 결과는 아니다. Claude는 별도 MySQL 8.0.46에서 합성 데이터로 신규 설치, 실패 시나리오, 역변경 실행, 앱 연동 및 자동화 테스트 68건 통과를 독립 확인했다고 보고했다. 실제 mytripdb 데이터는 Claude가 확인하지 않았다.

### 009 방문 횟수 관리 (기존 이력)

`unlimited_visit_yn`은 대문자 `Y` 또는 `N`이다. `Y`이면 `visit_count`는 `NULL`이고, `N`이면 0 이상의 정수다. 방문 상태와 무제한 방문 여부는 독립적이다.

MySQL에서 CHECK 제약을 강제하려면 8.0.16 이상이 필요하다. 적용 전 두 테이블의 스키마와 데이터를 백업하고 쓰지 않는 시간에 실행한다. `--force` 없이 실행해 사전 검증 오류에서 중단되도록 한다. 기존 `-1`은 `Y/NULL`로 변환하고, 0 이상은 기존 횟수를 유지하며 `N`을 부여한다. 승인된 예외인 `Korea Republic`(`country_id=1`)의 기존 `NULL`은 `Y/NULL`로 변환한다. 그 외 기존 `NULL`이나 `-1`보다 작은 값이 있으면 적용을 중단한다. `WANT`이면서 횟수가 0이 아닌 행은 사전 조회에서 보고한다.

009 직후 상태를 역사적으로 되돌리는 경우에는 `migrations/archive/rollback/009_add_unlimited_visit_yn.sql`을 실행한다. 롤백은 `Y` 행을 `-1`로 복원하며, `Korea Republic`(`country_id=1`)의 `Y` 행은 적용 전 확인한 값인 `NULL`로 복원한다. 이후 제약과 신규 컬럼을 제거한다. MySQL의 DDL은 암시적으로 커밋되므로 일부 단계가 실패하면 현재 스키마와 백업을 대조한 뒤 복구한다.

현재 DB에서 009 이전으로 되돌리려면 이후 변경 및 애플리케이션 호환성을 먼저 검토해야 한다. 보관된 롤백은 신규 설치 절차가 아니다.

## 013 적용과 복구

`country_visit_count_view`는 `trip_country_list`를 국가 ID별로, `location_visit_count_view`는 `trip_location_list`를 도시 ID별로 집계한다. 두 뷰는 각각 마스터의 모든 ID와 `unlimited_visit_yn`, 실제 횟수 `actual_visit_count`, 조회용 `visit_count`를 반환한다. 삭제되지 않은 여행만 `COUNT(DISTINCT trip_id)`로 세며 달력 표시와 방문 날짜는 무관하다. 기록이 없으면 실제 횟수는 0이고 무제한이면 조회용 값만 NULL이다. 앱은 두 뷰의 조회용 값을 표시·검색·정렬에 사용한다. 국가 상세의 도시 목록과 여행 탐색도 같은 기준을 따른다. 기존 수동 횟수는 보정하거나 합산하지 않는다. 009 제약에 따라 신규 일반 항목은 0, 무제한은 NULL을 저장한다. 일반 항목 수정 시 저장 횟수는 유지하며 무제한으로 전환하면 NULL, 해제하면 0을 저장한다. 무제한 해제 직후 화면에는 여행 기록에서 집계한 횟수가 표시된다.

1. 012 완료 후 기존 DB는 쓰기와 다른 스키마 변경을 중지하고 적용 직전에 백업·별도 복원 검증을 마친다. 적용 계정의 객체 조회 및 CREATE VIEW 권한과 원본 테이블 SELECT 권한을 확인한다. 두 뷰는 SQL SECURITY INVOKER이므로 조회 계정에도 뷰와 원본 데이터 조회 권한이 필요하다.
2. [사전 점검](../scripts/check_migration_readiness.sql) B-5에서 대상 DB와 충돌 조회 0행을 확인한다. 같은 이름의 테이블이나 뷰가 있으면 중단하고 기존 객체의 정의와 적용 이력을 확인한다. 기존 객체를 덮어쓰거나 삭제하지 않는다.
3. 오류 시 즉시 중단하도록 [013](../migrations/013_visit_count_views.sql)을 한 번 실행한다. B-5를 다시 실행해 두 이름 모두 VIEW인지 확인하고 각 뷰의 행 수를 해당 마스터와 대조한다. [비교 SQL](../scripts/compare_visit_counts.sql)의 `actual_minus_manual`은 실제 횟수에서 수동 횟수를 뺀 값이며 무제한은 NULL이다. [매핑 점검](../scripts/review_visit_mappings.sql)에서 다중 행은 재방문일 수 있다.
4. 두 CREATE VIEW는 개별 커밋되므로 두 번째 실패 시 첫 번째가 남을 수 있다. 실행을 멈추고 B-5 결과와 실행 로그, SHOW CREATE VIEW 정의를 대조한다. 이번 실행에서 국가 뷰만 생성됐다면 `DROP VIEW country_visit_count_view`만 실행한다. 소유 이력이 불명확하면 삭제하지 않는다. 두 뷰 모두 이번에 생성됐고 전체 취소가 필요하면 [013 롤백](../migrations/rollback/013_visit_count_views.sql)을 실행한다. 원인을 해결하고 B-5 충돌 0행을 재확인한 후 013 전체를 다시 적용하고 검증한다.

[Windows MySQL 통합 테스트 실행 방법](../README.md#013-방문-횟수-view-통합-테스트)

## 014 방문 평가 적용과 복구

여행 상세에서 방문 기록별로 1~10 정수 한 건을 저장한다. 미평가와 취소는 행이 없는 상태다. 앱은 여행 행을 먼저 잠근다. 방문 대상 ID가 바뀌면 같은 트랜잭션에서 평가를 삭제하고 날짜 변경만으로는 삭제하지 않는다. 방문을 물리 삭제하면 FK가 평가를 삭제한다.

`country_score_view`와 `location_score_view`는 대상 ID별로 활성 여행의 평가를 AVG와 COUNT로 집계한다. 평가 건수는 점수가 있는 개별 방문 기록 수다. 013 방문 횟수는 대상별 `COUNT(DISTINCT trip_id)`로 계산한다. 한 여행에서 같은 곳을 네 번 방문해 모두 평가하면 평가 4건, 방문 1회다. 삭제된 여행의 평가 행은 보존되며 복구 즉시 집계된다. 평가가 없으면 avg_score는 NULL, score_count는 0이다. 목록은 평균 원값으로 정렬하고 NULL을 마지막에 둔다. 화면에서만 소수 둘째 자리에서 사사오입해 첫째 자리까지 표시한다. 예를 들어 8.25는 8.3으로 표시한다.

1. 쓰기를 중지하고 백업 및 복원 가능 여부를 확인한다. 013까지 적용된 DB에서 [사전 점검 D](../scripts/check_migration_readiness.sql)를 실행한다. 013 뷰 두 개만 조회되고 014 이름 충돌이 없어야 한다. 평가 테이블은 baseline_009와 동일한 PK, FK 및 FK명과 같은 일반 인덱스가 있어야 한다. 동일 방문의 중복 평가, NULL, 범위 위반, 대응하는 방문이 없는 고아 평가가 한 건이라도 있으면 중단하고 데이터 처리 방침을 확인한다.
2. [014](../migrations/014_visit_scores.sql)를 오류 시 중단 모드로 실행한다. MySQL DDL은 문장별로 커밋되며 FK 재생성 전까지 쓰기를 재개하면 안 된다. 두 테이블의 SHOW CREATE TABLE과 SHOW INDEX에서 PK 유지, UNIQUE 한 개, CHECK, NOT NULL 및 CASCADE를 확인한다. 두 뷰 행 수와 각 마스터 행 수를 비교한 후 앱을 배포한다.
3. 전체 적용 후 되돌릴 때는 쓰기를 멈추고 [롤백](../migrations/rollback/014_visit_scores.sql)과 이전 앱을 함께 적용한다. 013은 유지한다. 롤백 SQL은 이미 삭제된 평가를 복원하지 않는다.

### 014 부분 실패 복구

쓰기를 계속 중지하고 대상 DB와 백업을 확인한다. 사전 점검 D에서 뷰 목록, 양쪽 평가 테이블의 SHOW CREATE TABLE과 SHOW INDEX, 고아 행을 확인한다. 고아 행 등 데이터 위반이 있으면 임의 수정 없이 중단한다. 아래 절차는 013으로 복귀하는 기준이다. 각 DDL은 별도로 커밋되므로 전체 파일을 재실행하지 않는다.

1. 평가 뷰가 0개, 1개 또는 2개인 경우 모두 롤백 첫 문장 `DROP VIEW IF EXISTS location_score_view, country_score_view`를 실행한다. 013 뷰는 유지한다.
2. 도시와 국가 평가 테이블의 상태를 각각 판별해 다음 표에 따라 [롤백 SQL](../migrations/rollback/014_visit_scores.sql)에서 해당 테이블의 문장만 실행한다. 첫 ALTER는 컬럼과 인덱스를 원복하고 두 번째 ALTER는 원래 FK를 추가한다.

| 확인한 테이블 상태 | 복구 작업 |
| --- | --- |
| NULL 허용, 일반 인덱스, 원래 FK 존재 | 미적용 또는 복구 완료 상태이므로 건너뛴다. |
| NOT NULL, CHECK, UNIQUE, FK 없음 | 적용 첫 ALTER까지만 완료됐다. 첫 롤백 ALTER에서 DROP FOREIGN KEY 행만 제거하고 실행한 뒤 두 번째 ALTER를 실행한다. |
| NOT NULL, CHECK, UNIQUE, CASCADE FK 존재 | 해당 테이블의 롤백 ALTER 두 문장을 순서대로 실행한다. |
| NULL 허용, 일반 인덱스, FK 없음 | 롤백 첫 ALTER까지 완료됐다. 두 번째 ALTER만 실행한다. |

3. 두 테이블 모두 기존 PK, 동일 이름의 일반 인덱스와 원래 FK, NULL 허용, 점수 CHECK 없음 상태인지 확인한다. 013 뷰 두 개가 남고 평가 뷰가 없으며 평가 데이터가 백업과 일치하는지 확인한다. 예상 외 상태에서는 추가 실행을 멈추고 검증된 백업으로 복구한다. 이전 앱으로 서비스를 재개하거나 사전 점검 D를 다시 통과한 후 014를 적용한다.

## 015 방문 도시 순서

1. 쓰기를 중지하고 백업 및 복원 가능 여부를 확인한다. [사전 점검 E](../scripts/check_migration_readiness.sql)에서 대상 DB, 014 평가 뷰 두 개, InnoDB 테이블과 기존 컬럼을 확인한다. 이미 `sort_order`가 있으면 재실행하지 않는다.
2. [015](../migrations/015_city_order.sql)를 한 번 실행한다. 기존 행은 모두 NULL이므로 같은 시작일에는 기존 방문 ID순이 유지된다. 상세 화면은 시작일 미입력 도시를 마지막에 둔다. 변경 전후 방문 ID 순서를 비교하고 앱을 배포한다.
3. 같은 국가 방문 회차 또는 같은 국가의 미확정 목록 안에서 시작일이 같은 도시만 이동한다. 국가 불일치, 방문 국가 미등록, 시작일 미입력 기록은 제외한다. 저장한 순위가 먼저 오고 NULL은 ID순으로 뒤따른다. 시작일을 바꾸면 순위를 초기화한다. 삭제 후 빈 순위는 허용하고 다음 순서 변경 시 해당 그룹을 1부터 다시 매긴다.
4. 국가 방문 기간 수정으로 같은 시작일의 미확정 도시와 회차 내 도시가 한 그룹으로 합쳐져도 기존 순위를 유지한다. 중복 순위를 허용하며 동률이면 `trip_location_id` 오름차순으로 표시한다. 합쳐진 그룹의 순서를 바꿔 저장하면 표시 순서대로 1부터 연속된 순위를 부여한다. 다른 그룹만 바꿔 저장하면 동률은 그대로 유지된다.
5. 복구 시 쓰기를 중지하고 순서 정보를 백업한다. 이전 앱으로 되돌린 뒤 [015 복구 SQL](../migrations/rollback/015_city_order.sql)을 실행한다. 수동 순서는 사라지며 DDL은 트랜잭션 롤백으로 취소되지 않는다.

## 016 방문 도시 메모와 외부 링크

1. 쓰기를 중지하고 백업과 복원 가능 여부를 확인한다. 015까지 적용한 뒤 [사전 점검 F](../scripts/check_migration_readiness.sql)에서 대상 DB, InnoDB, utf8mb4_0900_ai_ci, signed INT 방문 PK, sort_order 컬럼을 확인한다. memo 컬럼이나 새 테이블·FK 이름이 이미 있으면 중단한다.
2. [016](../migrations/016_visit_details.sql)을 오류 시 중단 모드로 한 번 실행한다. 기존 방문 수와 ID가 유지되고 메모는 모두 NULL이며 링크 테이블은 비어 있어야 한다. SHOW CREATE TABLE에서 visit_date DATE NULL, FK의 삭제·갱신 CASCADE와 복합 인덱스 (trip_location_id, sort_order, trip_location_url_id)를 확인하고 앱을 배포한다.
3. MySQL DDL은 문장별로 커밋된다. 첫 ALTER만 성공했다면 원인을 해결하고 CREATE TABLE만 다시 실행하거나, 쓰기 중지 상태에서 새 memo 컬럼만 제거해 원복한다.
4. 전체 복구 시 쓰기를 중지하고 메모와 링크를 별도 백업한다. 이전 앱과 [016 복구 SQL](../migrations/rollback/016_visit_details.sql)을 함께 적용한다. 링크 테이블과 메모 컬럼의 데이터가 모두 삭제된다. 첫 DROP만 성공했다면 테이블 부재를 확인한 뒤 나머지 ALTER만 실행한다.

여행 상세의 도시 수정 요청은 visit_version으로 방문 정보와 링크의 변경을 검사한다. memo나 urls를 생략하면 기존 값을 유지한다. 메모는 양끝 공백을 제거하고 공백뿐이면 NULL로 저장한다. urls는 표시 순서대로 보낸 JSON 배열이며 빈 배열은 전체 삭제를 뜻한다. 도시는 변경 확인 시 기존 평가와 메모, 링크를 지운다. 여행 논리 삭제는 이 데이터를 보존한다.

링크의 `visit_date`는 실제 여행 날짜다. 방문 도시의 도착일과 출발일이 모두 있으면 두 날짜를 포함한 범위에서 선택한다. 날짜를 지정하지 않으면 NULL로 저장한다. 날짜 오름차순으로 묶고 미지정 그룹을 마지막에 둔다. 그룹 안에서는 sort_order, trip_location_url_id 순으로 정렬한다.

수정 요청에 urls 또는 개별 visit_date가 없으면 기존 날짜를 유지하되, 방문 기간 밖으로 밀려난 날짜와 양 끝 중 하나가 없는 기간의 날짜는 NULL로 바꾼다. 명시적으로 제출된 범위 밖 날짜는 422로 거절한다. 날짜 변경도 방문 버전 검사와 같은 트랜잭션에 포함한다. 이 변경은 최초 배포 전 016에 포함했다. 이전 개발용 016을 적용했던 임시 DB는 새로 구성한다.
