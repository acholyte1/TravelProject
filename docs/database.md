# 데이터베이스 구조

## 개요

- 데이터베이스: `mytripdb`
- DBMS: MySQL
- 기준 파일: `migrations/000_init_schema.sql`
- 테이블: 7개
- 뷰: 1개

## `region_list`

지역 정보를 관리한다.

| 컬럼 | 타입 | NULL | 키/제약 | 기본값 |
| --- | --- | --- | --- | --- |
| `region_id` | `INT` | 불가 | PK, AUTO_INCREMENT | - |
| `region_name` | `VARCHAR(100)` | 불가 | - | - |

## `country_list`

국가와 방문 상태를 관리한다.

| 컬럼 | 타입 | NULL | 키/제약 | 기본값 |
| --- | --- | --- | --- | --- |
| `country_id` | `INT` | 불가 | PK, AUTO_INCREMENT | - |
| `country_name` | `VARCHAR(100)` | 불가 | UNIQUE | - |
| `country_name_ko` | `VARCHAR(100)` | 가능 | - | `NULL` |
| `visit_status` | `ENUM('TRIP','STAY','WANT')` | 가능 | - | `NULL` |
| `visit_count` | `INT` | 가능 | `chk_country_unlimited_visit_count` (009) | `0` |
| `unlimited_visit_yn` (009) | `CHAR(1)` | 불가 | `chk_country_unlimited_visit_count` | `'N'` |
| `region_id` | `INT` | 가능 | FK -> `region_list.region_id` | `NULL` |

애플리케이션은 국가명을 저장하기 전에 앞뒤 공백을 제거한다. 기존 DB에는 `migrations/003_add_unique_country_name.sql`을 적용해야 `UNIQUE` 제약이 반영된다.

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
| `in_date` | `DATE` | 가능 | - | `NULL` |
| `out_date` | `DATE` | 가능 | - | `NULL` |
| `stayed_day` | `INT` | 가능 | - | `NULL` |
| `is_deleted` | `TINYINT` | 가능 | - | `0` |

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

## `trip_country_score`

여행에서 방문한 국가의 점수를 관리한다.

| 컬럼 | 타입 | NULL | 키/제약 | 기본값 |
| --- | --- | --- | --- | --- |
| `country_score_id` | `INT` | 불가 | PK, AUTO_INCREMENT | - |
| `trip_country_id` | `INT` | 불가 | FK -> `trip_country_list.trip_country_id` | - |
| `country_score` | `INT` | 가능 | - | `NULL` |

## `trip_location_score`

여행에서 방문한 도시 또는 여행지의 점수를 관리한다.

| 컬럼 | 타입 | NULL | 키/제약 | 기본값 |
| --- | --- | --- | --- | --- |
| `location_score_id` | `INT` | 불가 | PK, AUTO_INCREMENT | - |
| `trip_location_id` | `INT` | 불가 | FK -> `trip_location_list.trip_location_id` | - |
| `location_score` | `INT` | 가능 | - | `NULL` |

## `country_region_view`

국가 목록 화면에서 국가와 지역 정보를 함께 조회하기 위한 뷰다.

| 출력 컬럼 | 원본 |
| --- | --- |
| `country_id` | `country_list.country_id` |
| `country_name` | `country_list.country_name` |
| `visit_status` | `country_list.visit_status` |
| `visit_count` | `country_list.visit_count` |
| `region_id` | `region_list.region_id` |
| `region_name` | `region_list.region_name` |

`country_list`와 `region_list`는 `LEFT JOIN`으로 연결된다.

## 마이그레이션 상태

| 파일 | 내용 | 저장소 기준 상태 |
| --- | --- | --- |
| `000_init_schema.sql` | 신규 DB 전체 구조 생성 | 기준 스키마 |
| `001_alter_trip_id_auto_increment.sql` | `trip_id` 자동 증가 보정 | 2026-06-10 수동 적용 기록 |
| `002_alter_visit_status_enum.sql` | 국가 및 여행지 방문 상태를 `ENUM`으로 제한 | 적용 예정 |
| `003_add_unique_country_name.sql` | 국가명 공백 정리 및 `UNIQUE` 제약 추가 | 적용 예정 |
| `007_add_country_name_ko.sql` | 한국어 국가명 컬럼 추가 및 국가-권역 뷰 갱신 | 적용 예정 |
| `008_add_location_name_ko.sql` | 한국어 도시명 컬럼 추가 | 적용 예정 |
| `009_add_unlimited_visit_yn.sql` | 국가 및 도시의 무제한 방문 여부와 방문 횟수 제약 추가 | 2026-12-10 로컬 `mytripdb` 적용 및 검증 |

현재 `mytripdb`의 두 대상 테이블에 `ENUM('TRIP','STAY','WANT')`이 적용되어 있다.

### 009 방문 횟수 관리

`unlimited_visit_yn`은 대문자 `Y` 또는 `N`이다. `Y`이면 `visit_count`는 `NULL`이고, `N`이면 0 이상의 정수다. 방문 상태와 무제한 방문 여부는 독립적이다.

MySQL에서 CHECK 제약을 강제하려면 8.0.16 이상이 필요하다. 적용 전 두 테이블의 스키마와 데이터를 백업하고 쓰지 않는 시간에 실행한다. `--force` 없이 실행해 사전 검증 오류에서 중단되도록 한다. 기존 `-1`은 `Y/NULL`로 변환하고, 0 이상은 기존 횟수를 유지하며 `N`을 부여한다. 승인된 예외인 `Korea Republic`(`country_id=1`)의 기존 `NULL`은 `Y/NULL`로 변환한다. 그 외 기존 `NULL`이나 `-1`보다 작은 값이 있으면 적용을 중단한다. `WANT`이면서 횟수가 0이 아닌 행은 사전 조회에서 보고한다.

009 적용에 성공한 DB를 되돌릴 때는 `migrations/rollback/009_add_unlimited_visit_yn.sql`을 실행한다. 롤백은 `Y` 행을 `-1`로 복원하며, `Korea Republic`(`country_id=1`)의 `Y` 행은 적용 전 확인한 값인 `NULL`로 복원한다. 이후 제약과 신규 컬럼을 제거한다. MySQL의 DDL은 암시적으로 커밋되므로 일부 단계가 실패하면 현재 스키마와 백업을 대조한 뒤 복구한다.
