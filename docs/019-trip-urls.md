# 019 여행별 외부 링크

여행 상세의 여행 메모 아래에서 링크를 관리한다. 간략 상세 팝업, 여행 등록·수정 폼, 방문 도시의 날짜별 링크는 각자 기존 동작을 유지한다. TRIP, WORK, LIFE, PICK 모두 사용 가능하다. 018 검토 전용 모드에서는 기존 유지보수 차단을 따른다.

## 배포와 복구

1. 대상 스키마와 백업을 확인한다. 016까지 적용된 DB 또는 018 확장 DB에서 `trip_list.trip_id`는 부호 있는 INT이고 테이블 엔진은 InnoDB여야 한다. 019는 018 변환이나 기능 플래그 변경을 수행하지 않는다.
2. [019 DDL](../migrations/019_trip_url.sql)을 한 번 적용한다. 기존 테이블이 있으면 재실행하지 말고 정의를 대조한다. MySQL DDL은 암시적으로 커밋된다.
3. 앱과 정적 파일을 함께 배포한다. 여행 상세에서 빈 목록, 링크 저장 및 새로고침, 기존 도시 링크를 확인한다. 배포 중 테이블이 아직 없으면 상세 페이지는 링크 영역을 생략하고 형식이 유효한 저장 요청은 503을 반환한다. 다른 조회 오류는 숨기지 않는다.
4. 앱을 되돌릴 때는 먼저 이전 앱과 정적 파일로 복구한다. 테이블은 남겨도 된다. 제거가 필요하면 쓰기를 중지하고 URL 데이터를 별도 백업해 복원 가능성을 확인한다. [롤백 SQL](../migrations/rollback/019_trip_url.sql)은 저장한 여행 URL 전체를 삭제한다. 재적용만으로 데이터가 복원되지 않는다.

여행을 소프트 삭제하면 링크를 보존하고 조회·쓰기를 차단한다. 부모를 물리 삭제하거나 PK를 변경할 때 019 FK는 CASCADE를 사용한다. 다른 방문 테이블의 FK가 부모 작업 자체를 제한할 수 있다.

## 저장 계약

`POST /trips/<trip_id>/urls`에 `trip_urls_version`과 JSON 배열 문자열 `urls`를 각각 한 번 전송한다. 배열의 행에는 기존 행의 정수 id 또는 신규 행의 null, 선택 title, 필수 url, 선택 platform을 넣는다. 플랫폼은 blog, instagram, youtube, map, other 중 하나이며 기본값은 other다. 제목 150자, HTTP(S) 주소 2,048자와 기존 016 검증을 공유한다. 동일 URL은 허용한다. 별도 개수 제한은 없고 요청 크기 제한은 적용된다.

목록 전체를 교체하는 계약이다. 요청에 없는 기존 ID는 삭제되며 빈 배열은 전체 삭제다. 화면은 초기 목록 개수를 검증하고 기존 링크를 모두 지울 때 확인을 받는다. 다른 여행의 ID나 중복 ID, 목록 누락 및 형식 오류는 422로 거부한다. 배열 순서대로 0부터 순번을 부여하고 변경된 행만 쓴다.

모든 쓰기는 새 트랜잭션에서 활성 부모 행을 먼저 잠근다. REPEATABLE-READ의 첫 일반 읽기를 부모 잠금 이후에 수행해 최신 목록의 버전을 비교한다. 기존 목록과 정렬 순서가 달라지면 409로 롤백한다. 잠금 대기 초과나 데드락도 409를 반환한다. 삭제된 여행은 404다. 여행명이나 도시 링크의 변경은 여행 URL 버전을 무효화하지 않는다. 별도 조회로 방문 집계에 URL 행이 섞이지 않는다.

## 개발자 검증

### Windows 전체 실행

[격리 실행기](../tests/run_regression.py)를 저장소 루트에서 아래처럼 실행한다. Windows용 MySQL 9.7 bin, Microsoft Edge, Node.js, Node에서 불러올 수 있는 playwright 패키지, Python 3.12에서 가져올 수 있는 requirements.txt 의존성과 Python playwright 패키지가 필요하다. Node 모듈을 외부에 설치했다면 NODE_PATH를 해당 node_modules 폴더로 지정한다. Python 의존성은 아래 인터프리터에서 import할 수 있게 준비한다.

```powershell
$python = 'C:\Users\acholyte\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
$env:TRAVEL_TEST_CHROMIUM_BIN = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
& $python -B tests/run_regression.py --mode default
if ($LASTEXITCODE -ne 0) { throw '기본 회귀 실패' }
& $python -B tests/run_regression.py --mode 018-split
if ($LASTEXITCODE -ne 0) { throw '018 분리 회귀 실패' }
```

MySQL 설치 위치가 다르면 각 명령에 `--mysql-bin "MySQL 실행 파일 폴더"`를 추가한다. 기본 경로는 `C:\Program Files\MySQL\MySQL Server 9.7\bin`이다. Edge 경로도 실제 설치 위치에 맞춘다. 실행기는 프로세스 내 DB 환경 변수를 임시 계정으로 덮어쓰고 .env 로드를 차단한다. 각 실행마다 새 임시 데이터 디렉터리와 루프백 포트에서 mysqld를 시작하고 포트·데이터 경로·REPEATABLE-READ를 확인한 뒤 테스트를 수집한다. 기존 Windows 뷰 테스트는 자체 임시 명명 파이프를 사용한다. 종료 시 실행기가 시작한 서버를 내리고 임시 디렉터리를 정리한다.

`default`는 018 비활성 상태로 시작한다. `018-split`은 018 활성 상태로 시작하고 아래 ‘018 실행 조건’의 구형 테스트에 한해 설정을 임시로 바꾼다. 두 모드 모두 전체 테스트를 수집한다. 수집 개수가 260개 미만이거나 수집·실행 개수가 다르거나 실패·오류·Skip이 있으면 비정상 종료한다. 독립 Edge 4종과 018 전역 강제 실행은 포함하지 않는다.

### 검증 범위

개인 DB 연결을 사용하지 않는다. [기존 격리 환경 설명](018-verification.md)을 참고해 폐기 가능한 서버의 포트와 데이터 디렉터리를 검증한 뒤 unittest 전체를 실행한다. [019 MySQL 및 입력 검증](../tests/test_trip_urls.py)과 [019 실제 Edge](../tests/trip-urls-edge.cjs)는 전체 실행에 포함된다. 선택 환경 변수 `TRIP_URL_SCREENSHOTS`에 기존 폴더를 지정하면 합성 여행의 상세 및 편집 화면을 1440, 390, 320px로 저장한다.

기존 독립 Edge 스크립트는 별도로 실행한다. city-period는 자체 화면을 사용한다. detail-close, calendar-filters, travel-filters에는 각각 격리 서버의 루트, /calendar, /travel 주소를 전달한다. 필터 검증에는 지역, 복수 여행과 국가, 해당 국가와 같은 여행에 연결된 도시 및 기간 데이터가 필요하다.

## 019 검증 시나리오 75개

아래 ID는 설계 시나리오다. 같은 테스트의 서로 다른 검증문을 개별 행으로 표시했다. 파일명이 없는 Python 테스트는 [test_trip_urls.py](../tests/test_trip_urls.py)에 있다. **Edge**는 [test_trip_urls_in_edge](../tests/test_rating_browser.py)가 실행하는 [trip-urls-edge.cjs](../tests/trip-urls-edge.cjs)다. HTTP 상태와 DB 행 비교를 구분해 기재했다.

### DB · 스키마와 이관

| ID | 검증 항목 | 실제 테스트 | 판정 근거 |
|---|---|---|---|
| DB-01 | 신규 테이블 생성 | test_schema_matches_016 | information_schema에서 InnoDB와 utf8mb4_0900_ai_ci 한 행 확인 |
| DB-02 | PK·FK | test_schema_matches_016 | PK trip_url_id, FK trip_id → trip_list.trip_id, 부모와 자식의 열 타입 일치 |
| DB-03 | 길이·NULL·기본값 | test_schema_matches_016 | visit_date를 제외한 016 열과 column_type, is_nullable, column_default, extra, collation_name 순서별 일치 |
| DB-04 | 복합 인덱스 | test_schema_matches_016 | seq_in_index 순서가 trip_id, sort_order, trip_url_id |
| DB-05 | 물리 삭제 CASCADE | test_migration_and_missing_schema | 다른 방문이 없는 부모 20 삭제 후 자식 0건 |
| DB-06 | PK 변경 CASCADE | test_migration_and_missing_schema | 부모 2 → 20 변경 후 자식 trip_id가 20 |
| DB-07 | 롤백·재적용 | test_migration_and_missing_schema | DROP 후 상세 200, 버전 속성 없음, 저장 503, 재적용 후 저장 200 |
| DB-08 | 016 보존 | test_migration_and_missing_schema | 롤백·재적용 전후 trip_location_url 전체 행 동일 |
| DB-09 | 018 조합 | test_deep_json_rejected_without_writes, test_all_types_and_review_mode | 019 → 018 기존 URL 행 동일, 018 → 019 네 유형 저장 200 |

### URL · 목록 변경

| ID | 검증 항목 | 실제 테스트 | 판정 근거 |
|---|---|---|---|
| URL-01 | 단건 등록 | test_empty_lists_read_before_parallel_inserts | 여행별 1개씩, 각 제목·URL·순번 0 일치 |
| URL-02 | 복수 등록 | test_diff_and_counts | 저장 200 후 세 행을 a, b, c로 읽음 |
| URL-03 | 제목 수정 | test_diff_and_counts | 수정한 첫 행 제목이 공백을 제거한 ‘일정’ |
| URL-04 | 주소 수정 | test_diff_and_counts | 첫 행 URL이 http://example.org |
| URL-05 | 플랫폼 변경 | test_diff_and_counts | 첫 행 other → map |
| URL-06 | 일부 삭제 | test_diff_and_counts | 앞 두 항목만 저장 후 DB가 (first, second)와 일치 |
| URL-07 | 전체 삭제 | test_diff_and_counts, Edge | 빈 배열 저장 200, DB 0행 및 확인 후 앵커 0개 |
| URL-08 | 순서 이동 | test_diff_and_counts, Edge | DB ID 순서 c,b,a 및 아래로 이동 후 두 번째 제목 확인 |
| URL-09 | 추가·수정·삭제·정렬 동시 저장 | test_diff_and_counts | c,b,a → 수정된 a, 기존 b, 신규 ID, 마지막 순번 2 |
| URL-10 | 중복 URL | test_diff_and_counts | 동일 LINK 3건이 각각 별도 행으로 저장됨 |
| URL-11 | 기존 PK·생성 시각 | test_diff_and_counts | first의 PK와 created_at은 원래 a와 동일 |
| URL-12 | 무변경 재저장 | test_diff_and_counts | 동일 목록 저장 후 세 행 전체와 버전 동일 |

### VAL · 입력과 출력

| ID | 검증 항목 | 실제 테스트 | 판정 근거 |
|---|---|---|---|
| VAL-01 | 제목 생략·공백 | test_boundaries_and_defaults, test_diff_and_counts | null·공백·빈 문자열 정규화와 제목 없는 DB 행이 None |
| VAL-02 | 제목 경계 | test_boundaries_and_defaults, test_invalid_rows | 한글 150자 보존, 151자 ValueError |
| VAL-03 | URL 경계 | test_boundaries_and_defaults, test_invalid_rows | 2,048자 보존, 2,049자 ValueError |
| VAL-04 | 앞뒤 공백 | test_boundaries_and_defaults | 공백을 붙인 최대 길이 주소가 원본과 일치 |
| VAL-05 | 공유 매개변수 보존 | test_diff_and_counts | DB 주소에 ?a=1&share=ABC#sheet 유지 |
| VAL-06 | 위험 스킴 | test_invalid_rows, Edge | javascript, file, data 거부 및 ftp 저장 오류 노출 |
| VAL-07 | 인증정보·호스트·포트 | test_invalid_rows | a@b, -a.org, 포트 0, 내부 공백에 ValueError |
| VAL-08 | 플랫폼 5종·기본값 | test_boundaries_and_defaults | 다섯 입력값 그대로 반환, 생략 시 other |
| VAL-09 | 미지원 플랫폼 | test_invalid_rows | docs 거부 |
| VAL-10 | JSON 형식·중첩 | test_reject_malformed_and_foreign_ids, test_deep_json_rejected_without_writes | null, 깨진 JSON, 객체, 빈 값, [null] 거부. 018에서 RecursionError 직접 주입 및 실제 5,000·100,000단계 배열 각각 422, 오류 메시지 확인, DB 행과 버전 불변 |
| VAL-11 | 누락·중복 필드 | test_reject_malformed_and_foreign_ids | MultiDict로 urls 또는 버전 누락·중복 시 422 |
| VAL-12 | 중복 행 ID | test_reject_malformed_and_foreign_ids | (1,1) 거부 422, 전체 행 동일 |
| VAL-13 | 타 여행 ID | test_reject_malformed_and_foreign_ids | 여행 2의 행 ID 2를 여행 1에 전송 시 422, 양쪽 행 동일 |
| VAL-14 | 미존재 ID | test_reject_malformed_and_foreign_ids | ID 999 거부 422 |
| VAL-15 | HTML 제목 | Edge | 두 번째 링크에 <img 문자열 표시, 실제 img 요소 0개 |
| VAL-16 | 요청 크기 초과 | test_reject_malformed_and_foreign_ids, test_multipart_urls_field_limit | 전체 요청 128바이트 임시 제한 초과 시 413. 실제 multipart urls 필드 500,000바이트는 200, 500,001바이트는 413. 행과 버전 동일 |

### TX · 동시성과 정합성

| ID | 검증 항목 | 실제 테스트 | 판정 근거 |
|---|---|---|---|
| TX-01 | 같은 버전의 수정 충돌 | test_prior_snapshot_and_stale_edits, Edge | winner 저장 후 stale 수정 409, winner 보존 및 두 번째 탭 새로고침 안내 |
| TX-02 | 동시 신규 등록 | test_parallel_saves | 같은 여행의 두 요청 상태를 정렬하면 [200,409], DB 1행 |
| TX-03 | 삭제 후 수정 | test_prior_snapshot_and_stale_edits | 전체 삭제 후 구버전 ID 2 수정 409, DB 0행 |
| TX-04 | 재정렬 후 삭제 | test_prior_snapshot_and_stale_edits | 재정렬 전 버전으로 일부 삭제 시 409, 재정렬 결과 그대로 |
| TX-05 | 부분 변경 후 롤백 | test_rollback_after_partial_write | 첫 행 UPDATE 후 INSERT 오류 주입, 행 전체가 저장 전과 동일 |
| TX-06 | 잠금 실패 | test_rollback_after_partial_write | 1205와 1213 주입 시 각각 409, 원래 데이터 보존 |
| TX-07 | 여행 삭제와 저장 경합 | test_delete_wins_against_waiting_writer, test_writer_wins_against_delete | 삭제 선점 시 저장 404, 저장 선점 시 저장 200·삭제 302·링크 유지 |
| TX-08 | 삭제 여행 차단 | test_delete_wins_against_waiting_writer, test_writer_wins_against_delete | 상세 GET 및 저장 POST 모두 404 |
| TX-09 | 서로 다른 여행 저장 | test_empty_lists_read_before_parallel_inserts, test_parallel_saves | 양쪽 빈 목록을 읽은 뒤 barrier 통과 확인, [200,200], 소유 여행별 제목·URL·순번 일치, 반복 저장 성공 |
| TX-10 | 여행명과 독립 | test_prior_snapshot_and_stale_edits | 이름 변경 직전 토큰으로 재정렬 200 |
| TX-11 | 도시·여행 동시 저장 | test_parallel_city_and_trip_links | 두 POST 200, trip_url에는 Trip, trip_location_url에는 City |
| TX-12 | 임의 순번 무시 | test_diff_and_counts | 모두 sort_order 500을 보내도 배열 순서 c,b,a에 순번 [0,1,2] 할당 |

### UI · 실제 Edge

| ID | 검증 항목 | 실제 테스트 | 판정 근거 |
|---|---|---|---|
| UI-01 | 빈 목록 | Edge | 등록된 외부 링크가 없다는 안내 문구 확인 |
| UI-02 | 팝업 열기·닫기 | Edge | 관리 버튼 클릭 후 입력 가능, 취소 후 dialog 비표시 |
| UI-03 | 복수 추가 | Edge | 3개 추가·저장 후 앵커 3개, 날짜 선택기 0개 |
| UI-04 | 접기·펼치기 | Edge | 기존 항목 aria-expanded가 Enter 전 false, 이후 true |
| UI-05 | 제목 대체 | Edge | 마지막 링크에 photos.example.org 표시 |
| UI-06 | 새 탭 | Edge | target과 rel이 각각 _blank, noopener noreferrer |
| UI-07 | 긴 제목·URL·이모지 | Edge | 여행🌏 35회 반복 제목과 경로 1,900자 입력값 보존. 저장·재로드 후 제목 표시, 도메인, href·title 원문과 1440·390·320px 링크·패널·문서의 가로 넘침 검사 |
| UI-08 | 이동 경계 | Edge | 첫 행 위로 및 마지막 행 아래로 버튼 비활성 |
| UI-09 | 순서 영속성 | Edge | 첫 항목 아래로 이동·저장·문서 재로드 후 두 번째 앵커에 변경한 제목 |
| UI-10 | 취소 | Edge | 신규 입력 취소 후 재로드 없이 즉시 재진입해 0행 확인. 이어서 새로고침 후 빈 목록 안내와 재진입 0행 확인. 전체 삭제 확인 취소 시 팝업 유지 |
| UI-11 | 오류 시 입력 유지 | Edge | ftp 거부 후 경고 표시와 기존 ‘여행 여정표’ 제목 유지 |
| UI-12 | 충돌 안내 | Edge | 먼저 연 탭에서 뒤늦게 저장하면 경고에 ‘새로고침’ 포함 |
| UI-13 | 모바일 | Edge | 390px와 320px에서 문서 및 팝업 scrollWidth가 표시 폭 이하 |
| UI-14 | PC | Edge | 1440px에서 같은 폭 검사와 이동·취소 통과 |
| UI-15 | 키보드 및 포커스 | Edge | Enter로 펼치고 이동 후 document.activeElement가 이동한 항목의 접기 버튼 |
| UI-16 | 도시 편집 분리 | Edge | 여행 링크 삭제 후 도시 수정에서 날짜 선택기 표시, 여행 편집에서는 0개 |

### REG · 기존 회귀

| ID | 검증 항목 | 실제 테스트 | 판정 근거 |
|---|---|---|---|
| REG-01 | 016 CRUD·정렬 | test_visit_mysql.py test_visit_details | 역순 저장 후 b와 제목 수정된 a가 순서대로 남고 일부 삭제 후 b만 유지 |
| REG-02 | 도시 링크 날짜 | test_visit_mysql.py test_link_dates, visit-details-edge.cjs | 기간 축소 시 범위 밖 날짜만 해제, 1월 1일·3일·미지정 그룹 및 링크 3,1,0,2,4 순서 확인 |
| REG-03 | 여행 등록·수정·삭제 | test_visit_mysql.py test_calendar_visibility_round_trip, test_trips.py test_delete_trip_is_soft_delete | 등록·수정 302, 삭제 SQL에 is_deleted = 1, 커밋 확인 |
| REG-04 | 방문 수 | test_diff_and_counts | 국가·도시 방문 횟수 뷰 및 원본 행 전후 동일 |
| REG-05 | 대시보드 | test_diff_and_counts, test_visit_mysql.py test_dashboard_read_only_016_schema | load_dashboard 입력 전체 동일, 기존 여행 수 1·여행 일수 2·평균 8.5 |
| REG-06 | 만년달력 | test_visit_mysql.py test_calendar_visibility_round_trip, calendar-filters-edge.cjs | 숨김 여행 제외, 날짜별 건수와 표시 카드 수 일치 |
| REG-07 | 지도·탐색기 | test_world_map.py test_echarts_render_offline_and_marker_colors, travel-filters-edge.cjs, detail-close-edge.cjs | 242개 키 SVG 렌더, 필터 초기화 후 전체 건수 복귀, 닫은 상세 재선택 |
| REG-08 | 도시 순서·평점 | test_diff_and_counts, test_018_expand_mysql.py test_018_regression_memo_urls_order_calendar_and_pick_score | 기존 도시 행과 평점 행 동일, 순서 저장 200, PICK 평점 422, 일반 평점 8 |
| REG-09 | 목적별 집계·검토 | test_all_types_and_review_mode, test_018_expand_mysql.py test_n2_confirmed_open_life_without_common_observed_year_is_noop | URL 저장 전후 두 목적 뷰·confirmed_duplicate 관계·build_dashboard 전체 결과 동일, 별도 검토 확정 후 미검토 0 |
| REG-10 | 018 모드 | test_all_types_and_review_mode, test_migration_and_missing_schema | 활성 네 유형 200, 검토 전용 GET·POST 503 및 8행 유지, 기본 모드 재적용 후 저장 200 |

### 후속 공통 보안 작업

애플리케이션의 상태 변경 요청에 대한 CSRF 방어를 공통 과제로 남긴다. `POST /trips/<trip_id>/urls`도 대상이다. 로그인이나 세션에 의존하는 환경에서는 사용자 의도와 다른 목록 교체·전체 삭제 위험을 검토해야 한다. 버전 비교는 동시 수정 방지용이고 화면의 삭제 확인은 직접 요청을 막지 않는다. 후속 작업에서 공통 토큰 발급·검증, 폼과 fetch 연동, 누락·변조·교차 출처 요청의 거부 및 데이터 보존을 함께 검증한다. 이번 변경에서는 CSRF 처리 구조를 유지했다.


잠금 오류 1205와 1213은 실제 DB에서 일부 쓰기를 마친 뒤 오류를 주입해 롤백을 확인한다. 두 탭의 충돌과 여행 간 경합은 별도 연결로 검증한다. 합성 데이터로 016 링크, 방문·평점 행, 방문 횟수 뷰, 대시보드 입력 및 018 목적별 뷰를 대조한다.

| Edge 뷰포트 | 여행 메모 아래 | 링크 관리 팝업 |
|---|---|---|
| 1440 × 900 | [상세](019-evidence/detail-1440.png) | [편집](019-evidence/editor-1440.png) |
| 390 × 900 | [상세](019-evidence/detail-390.png) | [편집](019-evidence/editor-390.png) |
| 320 × 900 | [상세](019-evidence/detail-320.png) | [편집](019-evidence/editor-320.png) |

## 최초 구현 검증 결과 (569f0b2)

기준 main `46236dae437578b994db005a4180f19fce5f3576`에서 기존 243개가 모두 통과했다. Windows 내장 Python 3.12.13, 격리 MySQL 9.7.0 REPEATABLE-READ, Edge 159.0.4402.78 환경에서 최종 257개가 116.767초에 통과했다. 실패·오류·Skip은 각각 0개다. 실행한 테스트 이름을 대조해 기존 243개와 신규 14개를 확인했다. 별도 실행한 city-period, detail-close, calendar-filters, travel-filters의 종료 코드는 모두 0이다. 화면은 데스크톱 Edge의 뷰포트 검증이며 개인 DB를 사용하지 않았다.

초기 검증에서 서로 다른 여행의 동시 저장 중 409가 발생했다. 자식 범위 잠금을 제거하고 부모 잠금 후 최초 일반 조회를 수행하도록 변경했다. CASCADE는 기존 방문 FK의 영향을 받지 않는 별도 여행으로 검증했다. 초기화 실패는 정상 페이지 응답의 목록만 비워 재현했다.

## 병합 전 독립 QA 보완

### M1 · 동시 저장

두 요청은 서로 다른 활성 여행을 각각 잠그고 실제 빈 링크 목록을 조회한다. test_empty_lists_read_before_parallel_inserts는 조회가 끝난 직후 두 스레드를 Barrier에 모아 양쪽 모두 읽기를 마쳐야 INSERT할 수 있게 한다. 동기화 지점 도달 여부, 두 응답 200, 여행별 제목·주소·순번과 총 행 수를 확인한다. 운영 코드의 잠금 순서와 SQL은 유지했다.

격리 MySQL 9.7.0 REPEATABLE-READ에서 정상 구현이 통과했다. 테스트 프로세스 메모리에서만 자식 SELECT에 FOR UPDATE를 추가한 변이는 3회 모두 MySQL 1213을 일으켰다. 매회 한 요청이 409를 반환해 [200, 200] 검증이 실패했다. 변이 코드는 저장소에 포함하지 않았다.

### L1 · 깊은 JSON

018의 reject_new_special_dates가 urls 필드를 읽다가 RecursionError를 만나면 JSON 오류와 HTTP 422를 반환한다. 기존 500을 재현한 뒤 5,000단계 중첩 배열에 대해 오류 메시지, DB 전체 행 및 버전 불변을 확인했다. 019를 먼저 적용한 데이터도 018 변환 후 보존된다. 반대 순서는 test_all_types_and_review_mode에서 검증한다.

### 018 실행 조건

- 기본 실행은 017 호환 모드에서 시작하고 018 전용 테스트가 실제 이관 및 플래그 전환을 수행한다.
- 모드별 추가 실행은 018 활성 상태에서 시작한다. 격리 실행기는 기존 스키마·응답을 전제하는 test_countries, test_dashboard, test_dashboard_browser, test_locations, test_region_validation, test_trip_countries, test_travel, test_trips, test_visit_mysql, test_visit_delete, test_rating_browser 모듈을 각 테스트 동안 기존 모드로 설정하고 복구했다. test_trip_urls_in_edge는 이 설정에서 제외했다. 019의 MySQL·Edge 테스트는 018 확장과 데이터 변환, 부모 연결, 검토 테이블 및 뷰 생성을 거친다. 기존 테스트 자체의 모드 전환은 유지했다.
- 별도로 018을 전역 활성화해 테스트별 외부 모드 조정 없이 전체 실행했다. 이전 569f0b2에서는 257개 중 116개 메서드에서 실패 또는 오류가 발생했다. 보완 후에는 259개 중 106개였다. 실패·오류 메서드 집합을 비교해 새로 실패한 메서드가 없고 019 관련 10개가 해소됐음을 확인했다. 남은 106개에는 018 열이 없는 기존 DB에서 trip_type, pick_yn을 조회하는 경우와 기존 SQL·응답을 기대하는 모의 테스트가 포함된다. 이 조건의 전체 실행은 통과하지 않았다.

| 실행 | 결과 |
|---|---|
| 기본 전체 | 259/259 통과, 172.634초, 실패·오류·Skip 0 |
| 018 활성 시작 및 기존 모드별 분리 | 259/259 통과, 158.690초, 실패·오류·Skip 0 |
| 018 전역 강제 | 실패 185, 오류 98 (하위 검증 포함, 고유 메서드 106개) |
| 독립 Edge | city-period, detail-close, calendar-filters, travel-filters 각각 종료 코드 0 |

이전 257개 테스트 이름을 두 전체 통과 실행과 대조했다. 추가된 두 메서드는 M1과 L1이다. 실제 Edge 159.0.4402.78을 사용했다. 전역 강제 실행과 독립 Edge 실행 이후에 TX-12의 순번 배열과 REG-09의 검토 관계·대시보드 비교를 보강했고, 이 두 검증을 포함해 기본 및 모드별 전체 실행을 마쳤다.

## 2차 독립 QA 후 테스트 보완

### L2 · JSON 재귀 예외

018 활성 상태에서 app.py의 json 모듈 참조만 대체하고 loads에 RecursionError를 주입한다. 입력은 정상이라면 전체 삭제에 해당하는 빈 배열이다. 호출 인자와 호출 횟수 1회를 확인해 다른 파서의 일반 검증으로 우연히 통과하는 경우를 구분한다. 같은 테스트에서 모의 객체를 해제하고 실제 5,000단계와 100,000단계의 배열 문자열도 multipart로 전송한다. 매번 HTTP 422, JSON 오류 메시지, 저장된 전체 행 및 버전 불변을 확인한다.

기준 커밋의 임시 사본에서 reject_new_special_dates의 RecursionError 처리만 제거했다. 이 환경에서는 직접 주입과 실제 중첩 두 입력이 모두 500으로 바뀌어 세 하위 검증이 실패했다. Python 실행 환경이 달라도 직접 주입은 재귀 깊이 임계값에 의존하지 않는다.

### L3 · 취소와 상세 화면

신규 입력을 취소하고 문서를 다시 불러오기 전에 팝업을 열어 0행을 검사한다. 이후 새로고침하고 서버 응답으로 렌더링된 빈 목록과 편집 0행을 다시 확인한다. 별도 임시 사본에서 팝업을 다시 열 때 이전 폼을 재사용하도록 변이한 결과 첫 번째 검사에서 실제 1행, 기대 0행으로 실패했다. 두 변이는 테스트 대상 임시 사본에만 적용했다.

UI-07은 기존 편집 중 확인에 더해 긴 제목과 URL을 실제로 저장한다. 상세 페이지의 표시 문자열은 제목과 호스트명이다. 전체 주소는 링크의 href와 title에서 검증한다.

### VAL-16 · 요청 크기 근거

- 기존 128바이트는 MAX_CONTENT_LENGTH를 테스트 중에만 낮춰 전체 요청 제한을 검증하는 값이다. 검증 환경의 Flask 3.1.3 기본 MAX_CONTENT_LENGTH는 None이다.
- Flask 3.1.3의 flask/app.py 기본 MAX_FORM_MEMORY_SIZE는 500,000바이트다. flask/wrappers.py의 Request.max_form_memory_size가 앱 설정을 읽고 Werkzeug 3.1.9의 werkzeug/formparser.py MultiPartParser.parse가 파일이 아닌 필드의 누적 바이트 수가 한도를 초과하면 RequestEntityTooLarge를 발생시킨다.
- 신규 테스트는 설정을 덮어쓰지 않고 실제 앱 설정값을 확인한다. 브라우저의 FormData와 같은 multipart/form-data에 기존 행을 나타내는 JSON과 ASCII 공백을 넣어 urls 필드만 정확히 500,000바이트와 500,001바이트로 만든다. 각각 200과 413을 검증한다. 전체 HTTP 본문 크기나 여행당 링크 수 한도를 의미하지 않는다. 별도 프록시 설정은 검증 대상에 포함하지 않았다.

### 최종 실행 기록

기준 커밋 `7dbd66a`의 259개 메서드와 두 실행의 테스트 이름을 대조했다. 추가된 한 건은 test_multipart_urls_field_limit이다. Windows 내장 Python 3.12.13, 격리 MySQL 9.7.0 REPEATABLE-READ, Microsoft Edge 159.0.4402.78을 사용했다.

| 실행 | 결과 | 실패 / 오류 / Skip |
|---|---|---|
| default | 260/260 통과 (168.006초) | 0 / 0 / 0 |
| 018-split | 260/260 통과 (139.573초) | 0 / 0 / 0 |
| 별도 Edge | city-period, detail-close, calendar-filters, travel-filters 모두 종료 코드 0 | 0 / 0 / 0 |

위 표는 정상 코드 실행 결과다. L2·L3의 결함 재현은 별도 사본에서 실행했다. 018 전역 강제 실행, 독립 Edge 4종 통합 및 공통 CSRF 개선은 이번 범위에서 제외했다.
