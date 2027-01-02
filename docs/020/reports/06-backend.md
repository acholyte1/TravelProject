# 020 6단계 백엔드 구현 및 자체 검증 보고

기준은 `a2fa622ca04429fc340c2931c01056398a3cd3b9`이며 작업 브랜치는 `refactor/020-06-backend`다. **[6단계 최종 승인 및 종료](#phase6-close)** · [독립 QA 조건부 승인 보완](#qa6) 완료. 양쪽 Python 각각 회귀 304회와 독립 Edge 4종, 실행기 5건이 통과했다. [최종 결과](#전체-회귀와-보존-기준) · [승인 설계서](05-mvc-design-plan.md) 아래는 실행 순서대로 남긴 이력이다.

## 6-0 기준 확인

Python 3.12.14와 격리 MySQL 9.7.0에서 [기준 회귀](06-logs/baseline312.log)를 실행했다. 현행 253회, 마이그레이션 39회, 구형 재현 12회로 총 304회 통과했다. 별도 Edge 4종도 통과했다. 실패·오류·Skip·누락은 0건이다. 기존 156개 파일의 [실행 전](06-logs/baseline-before.sha256)과 [실행 후](06-logs/baseline-after.sha256) SHA-256이 일치했다.

[비교 도구](../../../tests/check_backend_contract.py)는 기준 Git 아카이브와 작업 사본을 각각 별도 프로세스로 호출한다. 같은 격리 데이터에서 경로·메서드·URL 생성, 주요 GET 응답 본문과 헤더, 검토 POST 상태와 이동 주소, 검토 행, SQL 인자와 연결의 확정·취소·종료 순서를 비교한다. [최초 비교](06-logs/compare0.log)에서 경로 28개와 일반 모드 228건, 검토 전용 86건의 SQL·거래 기록이 일치했다. 모든 쓰기 분기의 검증은 남아 있다.

## 6-1 실패 및 복구

홈·탐색 화면과 입력·기간 함수를 옮긴 뒤 일반 모드에서 GET `/api/travel/search`가 200 대신 500을 반환했다. [실패 로그](06-logs/compare1.log)에 기록된 NameError는 이번 이동으로 발생했다. Jinja 필터 등록은 바꿨지만 이동 당시 app.py 580행 travel_search에서 avg_score_display를 계산하는 직접 호출이 옛 이름을 사용했다. 재개 시 이 호출도 controllers.inputs.format_average_score로 연결하고 직접 참조를 전수 확인한 뒤 같은 기준으로 다시 비교해야 한다.

6-1의 신규 모듈과 등록 변경, 테스트 두 파일의 참조 변경을 되돌렸다. [복구 해시](06-logs/restored.sha256)에서 신규 비교 도구를 제외한 기존 156개가 기준과 일치한다. 새 격리 서버에서 [복구 후 비교](06-logs/restored.log)가 두 모드 모두 통과했다. 복구 후 전체 회귀는 반복하지 않았다.

6-1 이후의 단계별 회귀, 양쪽 Python 최종 회귀, 필수 시나리오 171개 개별 대조, 결함 주입, 사용자 가이드 현행화는 미완료다. Q1~Q4와 기존 기술 부채를 유지한다. 개인 DB 변경, 커밋·푸시·병합 및 7단계 작업은 수행하지 않았다.

## 6-1 재착수와 두 번째 중단

6-1 이동 함수의 호출·가져오기·별칭·문자열 패치를 검색했다. Jinja 등록과 travel_search의 직접 호출을 모두 `inputs.format_average_score`에 연결했다. test_trip_countries의 visit_period_conflicts와 outside_country_period는 services.periods로, test_visit_mysql의 VISIT_LOCK_RETRY_MESSAGE는 controllers.inputs로 연결했다. home·travel의 경로와 endpoint 이름은 유지했다. [재착수 비교](06-logs/compare1-retry.log)에서 여행 검색을 포함해 두 모드의 경로·응답·SQL 및 거래 기록이 기준과 일치했다.

[현행 회귀 545~555행](06-logs/current1-retry.log#L545-L555)에서 Python 3.12.14 현행 253회 중 252회 통과, 오류 1건으로 종료했다. test_rating_browser.RatingBrowserTest.test_trip_urls_in_edge에서 tests/test_rating_browser.py 118행의 make_server가 포트 0으로 요청해 5060을 배정받았다. tests/trip-urls-edge.cjs 28행의 최초 page.goto가 ERR_UNSAFE_PORT로 차단됐다. 해당 요청은 서버에 도달하지 않았고 링크 동작 단언도 실행되지 않았다. 이전 NameError와 구별한다. 실행기 종료 코드 1과 임시 자원 정리를 확인했다. 마이그레이션 및 6-2 이후는 실행하지 않았다.

8.3절에 따라 재착수 변경도 모두 복구했다. 위 직접 호출 수정은 다음 이동 시 다시 적용해야 한다. [복구 해시](06-logs/restored-retry.sha256)는 기준 156개와 비교 도구를 포함하여 직전 복구본과 동일하다. [새 격리 DB 비교](06-logs/restored-retry.log)가 통과했다. 이 결과로 Edge 오류를 해소 판정하지 않는다.

권장 조치는 브라우저 실행 전에 테스트 서버가 할당받은 포트를 확인하고 차단 포트인 경우 서버를 닫아 제한된 횟수만큼 다시 할당하는 것이다. 할당 실패는 오류로 남기고 브라우저 실행 후 재시도나 보안 설정 변경은 하지 않는다. test_rating_browser.py 네 곳, test_dashboard_browser.py와 edge_suite.py 각 한 곳이 같은 할당 방식을 쓴다. 범위 승인 전에는 적용하지 않는다.

## 설계 범위 외 예외 승인 및 6-1 세 번째 실행

사용자가 브라우저 포트 보완과 재착수를 승인했다. [공통 할당 함수](../../../tests/browser_server.py)를 test_rating_browser.py 4곳, test_dashboard_browser.py와 edge_suite.py 각 1곳에 적용했다. check_calendar_qa.py는 edge_suite를 거쳐 같은 서버를 관측한다. run_regression.py의 별도 MySQL 포트 할당은 유지했다.

루프백 포트 0으로 운영체제에 할당을 맡긴 뒤 스레드 시작 전에 검사한다. 차단된 소켓만 즉시 닫고, 허용된 서버는 바인딩을 유지해 포트를 확인한 뒤 다시 여는 사이의 충돌을 피한다. 최대 16회 모두 차단되면 오류로 끝낸다. 기존 스레드 설정, 종료·합류·닫기, 테스트 단언, 제한 시간과 브라우저 보안 설정은 유지했다.

[독립 검사](../../../tests/check_browser_server.py)에서 실제 5060 할당을 강제했다. [Python 3.12.14](06-logs/ports312.log)는 14582, [3.14.5](06-logs/ports314.log)는 14591로 바뀌었다. 양쪽 모두 이전 소켓 종료, 새 서버 HTTP 200, 스레드와 소켓 정리, 연속 차단 16회 오류와 정리를 확인했다. 향후 브라우저 차단 목록 변경 시 공통 함수 검토가 필요하다.

|검증|결과|
|---|---|
|[6-1 비교](06-logs/compare1-ports.log)|두 모드 모두 일치. 평점 직접 참조 보완 포함|
|[Python 3.12.14 현행 회귀](06-logs/current1-ports.log)|253회 모두 통과, 769.990초. test_trip_urls_in_edge에서 첫 요청 200과 Edge 159.0.4402.78 링크 검증 완료|
|[마이그레이션](06-logs/migration1-ports.log)|39개 선택 후 그룹 300초 초과. 마지막 출력은 test_score_partial_ddl_recovery. 개별 단언 실패로 판정할 수 없음|
|[복구 후 비교](06-logs/restored-ports.log)|두 모드 일치. [중단 시 해시](06-logs/stopped-ports.sha256)와 [복구 후 해시](06-logs/restored-ports.sha256) 보존. 직전 복구본과의 차이는 포트 관련 5개 파일뿐|
|[복구본 대조 진단](06-logs/migration-control-ports.log)|동일 300초 초과. test_live_counts의 임시 MySQL 종료 구간에서 중단. 두 실행 모두 종료 코드 1, 작업 객체 내 활성 프로세스 0, 임시 작업 폴더 정리 확인|

6-1 이동 코드 없이도 시간 초과가 발생했다. 이전 기준 실행에서는 39회가 227.456초에 끝났다. 이번 지연 원인은 미확정이다. test_visit_count_views.py의 개별 MySQL 초기화·종료 및 앞선 테스트별 소요 시간을 분리 관측할 필요가 있다. 제한 시간과 검증 범위는 변경하지 않았다. 6-2 이후는 미착수이며 양쪽 Python 최종 회귀와 결함 주입, 사용자 가이드 갱신은 남아 있다.

## 마이그레이션 시간 초과 진단 결과

**판정은 6-1 보류 유지다.** 두 실패 모두 그룹 전체에 주어진 300초를 소진했다. 마지막 출력에 나온 시험 하나의 제한 시간 초과로 해석할 수 없다. 6-1 이동분을 복구한 상태에서도 재현됐고, 같은 코드의 이번 진단에서는 재현되지 않았다. 지연 누적과 서버 초기화 시간 변동은 확인했다. 당시 시스템이 느려진 원인은 확정할 수 없다.

### 실행 조건과 증빙

- Python 3.12.14, Windows, 임시 MySQL 9.7.0, REPEATABLE-READ. 6-0 복구본과 승인된 포트 보완 유지. 개인 DB 연결 없이 [기존 실행기](../../../tests/run_regression.py)의 migration 그룹만 1회 실행했다. 전체 회귀는 0회다.
- 별도 프로세스 메모리에서만 RequiredResult.startTest부터 stopTest까지, unittest 준비·본문·정리, PyMySQL 쿼리 종류별 누적 시간, mysqld 자식 프로세스, 공통 서버 상태를 관측했다. 기존 명단, 하위 시나리오 확인, 단언, Windows 작업 객체, 종료 코드, 300초 제한은 그대로 적용했다. [진단 원본 로그](06-logs/migration-timing.log)에서 MEASURE 행은 계측 결과다.
- 39개 통과, 실패·오류·Skip·누락 0개. unittest 87.693초, 자식 워커 측정 시작부터 공통 서버 종료까지 92.383초, 출력 파일 최초 생성부터 마지막 기록까지 92.780초다. 이번 결과는 이전 실패를 대체하지 않는다.
- 실행기에서 [worker_guard.py](../../../tests/worker_guard.py)의 작업 객체 등록 후 워커 시작을 허용하면서 그룹 제한을 계산한다. 공통 MySQL 초기화, 테스트 수집, 각 시험의 준비와 정리, 서버 종료까지 포함된다. 개별 테스트 합계와 그룹 시간은 다르다.

### 이전 실패와 시간대 대조

같은 날짜의 원본 임시 출력과 보존 로그를 홈 경로와 줄 끝 공백·개행 정규화 후 대조했다. Windows 파일 생성 시각을 시작 근사치로, 32번 서버의 초기화 시작과 33번 서버의 종료 시각은 MySQL UTC 로그를 한국 시각으로 바꿔 사용했다. 첫 구간에는 공통 기동과 실행기 준비가 포함된다. 파일 생성 시점과 제한 시작 시점이 정확히 같지는 않다.

|실행|출력 시작 KST|32번 서버 초기화 시작 KST|그때까지 경과|32·33번 서버 구간|결과|
|---|---|---|---:|---:|---|
|[6-1 적용](06-logs/migration1-ports.log)|11:48:19.257|11:52:06.418|약 227.16초|59.37초|두 서버 종료 시 이미 약 286.53초. 38번까지 출력 후 강제 종료|
|[6-1 복구 대조](06-logs/migration-control-ports.log)|11:57:20.067|12:01:59.462|약 279.40초|24.11초 후 33번 종료 요청 기록, 종료 완료 미확인|33번 구간에서 제한 도달|
|[이번 계측](06-logs/migration-timing.log)|12:14:40.997|12:15:43.730|약 62.73초|21.33초|39개와 공통 서버 정리까지 완료|

- 복구 대조에서 마지막 여섯 시험이 시작되기 전에 시간을 소진했다. 첫 실패보다 앞 구간이 약 52초 더 길었다. 두 실패 모두 32번 이전에 이번 진단보다 164초 이상 더 걸렸다. 과거 로그에는 1~31번 각각의 타임스탬프가 없어 현재 측정치를 과거 각 시험에 대입하지 않았다.
- [test_visit_count_views.py](../../../tests/test_visit_count_views.py)의 두 시험은 각자 새 데이터 디렉터리로 초기화하고 독립 명명 파이프 서버를 시작한다. 첫 실패 당시 두 서버의 MySQL 초기화만 각각 13.10초, 13.33초였다. 이번에는 6.15초, 3.60초였다. [6-0 기준](06-logs/baseline312.log)의 두 서버 구간은 29.99초였다. 추가 서버 비용의 변동만으로 앞 구간의 지연은 설명되지 않는다.
- timeout 뒤 stdout과 stderr가 배출되므로 마지막 출력만으로 제한 도달 순간의 SQL이나 프로세스를 특정할 수 없다.

### 지연 구간과 자원

1. 공통 서버는 초기화 프로세스 2.607초를 포함해 준비 3.676초, 종료 0.589초였다. 별도 서버 두 시험은 총 21.725초다. 그중 준비 13.662초, 본문 3.867초, 정리 4.196초다. mysqladmin 종료 호출은 2.086초와 2.054초였다.
2. 1~31번 시험 합계 58.201초, 34~39번 7.738초다. 공통 서버 대상 PyMySQL CREATE·ALTER·DROP 호출은 1,758회, 합산 43.436초다. ALTER만 842회 28.311초다. 이는 쿼리별 경과의 합이며 테스트 시간에 포함된다. 공통 서버 자체 집계에서도 ALTER TABLE 845회 28.216초로 가장 컸다. 드라이버 계측 밖의 별도 클라이언트와 집계 범위가 다르다.
3. [가드 시험](../../../tests/test_018_access_guard.py)의 setUp은 시험마다 [018 픽스처](../../../tests/test_018_expand_mysql.py)를 생성한다. [방문 시험](../../../tests/test_visit_mysql.py)도 별도 스키마를 만든다. 테이블·인덱스 등 구조를 생성·변경·폐기하는 작업이 반복된다. 공통 서버의 데이터 동기화 횟수는 62에서 22,157로 증가했다. InnoDB 로그·데이터 파일 누적 I/O 대기는 종료 전 각각 9.908초와 5.977초였다. 디스크나 특정 외부 프로그램이 과거 실패의 원인이었다는 증거는 없다.
4. 공통 서버를 약 250ms 간격으로 337회 관측했다. 행 잠금 대기 횟수와 시간, 테이블 잠금 대기 횟수, 로그 공간 대기 모두 0이었다. 9번 test_ready 구간에 메타데이터 잠금 PENDING 1건이 한 표본에서 관측됐다. 실제 대기 길이나 점유자는 미확정이다. 서버 ALTER TABLE 누적 LOCK_TIME은 0.047초였다. 장기 잠금 대기 증거는 없다. 별도 명명 파이프 서버와 과거 실패 실행에는 같은 계측이 없어 잠금 부재를 단정하지 않는다.
5. 각 시험 종료 시 실행 중인 추적 대상 mysqld는 공통 서버 1개, Python 스레드는 메인과 관측자 2개로 일정했다. 관측 스레드 종료 후 공통 서버 연결은 관측용 1개, 잔여 시험 스키마·InnoDB 트랜잭션·Aborted_clients는 모두 0이었다. 최종 서버 종료 후 추적 중인 mysqld는 0개였다. 두 실패 로그 모두 작업 객체 active=0과 임시 폴더 삭제를 확인했다. 지속적인 누수는 관측되지 않았다.
6. 두 실패가 포함된 11:48~12:03 KST의 Windows System 로그에서 수준 1~3 이벤트가 검색되지 않았다. 과거 CPU·디스크 부하의 시계열이 없어 당시 병목 장치는 판정할 수 없다. 계측 자체의 비용과 실행 시점 차이도 있다.

### 시험별 시간

단위는 초다. 전체에는 준비와 본문, 정리가 포함된다. 중첩된 픽스처의 정리 호출이 중복 집계되지 않도록 아래 표는 전체에서 준비·본문을 뺀 나머지를 정리 및 기타로 표시한다. 32·33번은 mysql.exe로 별도 서버에 접속하므로 PyMySQL 구조 변경 시간은 측정 대상 밖이다.

#### test_018_access_guard.AccessGuardTests

|번호|메서드|전체|준비|본문|정리 및 기타|구조 변경 쿼리 합|
|---:|---|---:|---:|---:|---:|---:|
|1|`test_cache_race`|0.926|0.639|0.203|0.084|0.605|
|2|`test_cache_scope`|1.773|0.649|0.941|0.184|1.225|
|3|`test_column_contract`|2.730|0.732|1.908|0.091|1.045|
|4|`test_failure_classes`|0.864|0.661|0.101|0.102|0.662|
|5|`test_invalidation`|1.227|0.729|0.401|0.098|0.700|
|6|`test_partial_prepare`|1.392|0.530|0.758|0.103|0.867|
|7|`test_post_cutover_unreviewed`|1.300|0.759|0.431|0.109|0.734|
|8|`test_probe_timeouts`|1.496|1.354|0.059|0.082|1.256|
|9|`test_ready`|1.619|1.105|0.410|0.104|1.148|
|10|`test_relation_contract`|3.547|0.823|2.471|0.253|1.406|
|11|`test_restart_compatibility`|4.590|1.768|2.655|0.167|1.711|
|12|`test_review_metadata`|2.544|1.677|0.741|0.126|1.498|
|13|`test_review_only`|1.651|1.104|0.379|0.167|1.126|
|14|`test_schema_case`|1.948|1.655|0.116|0.177|1.565|
|15|`test_transaction_boundary`|2.565|0.991|1.262|0.313|1.931|
|16|`test_unconverted`|1.073|0.600|0.298|0.174|0.652|
|17|`test_view_contract`|3.307|1.907|1.286|0.114|1.748|

#### test_018_expand_mysql.Test018ExpandMySQL

|번호|메서드|전체|준비|본문|정리 및 기타|구조 변경 쿼리 합|
|---:|---|---:|---:|---:|---:|---:|
|18|`test_data_backfill_views_and_life_reversion`|2.164|0.948|1.060|0.156|1.847|
|19|`test_h1_gate_blocks_open_and_undated_life_on_real_mysql`|2.390|1.182|0.898|0.310|2.064|
|20|`test_interrupted_prepare_and_review_lifecycle`|2.030|0.607|1.128|0.295|1.339|
|21|`test_legacy_unlimited_loss_is_explicit_block_or_ack`|1.412|0.733|0.541|0.137|1.154|
|22|`test_n2_confirmed_open_life_without_common_observed_year_is_noop`|1.647|0.721|0.788|0.138|1.172|
|23|`test_nullable_link_immutable_trip_country_and_rerun`|1.240|0.798|0.345|0.096|1.041|
|24|`test_review_fk_cascade_and_same_destination`|2.305|1.252|0.836|0.217|2.033|
|25|`test_review_only_and_migrated_db_guard`|3.002|0.692|1.952|0.358|1.464|

#### test_018_independent_review.ReviewCounterexamples

|번호|메서드|전체|준비|본문|정리 및 기타|구조 변경 쿼리 합|
|---:|---|---:|---:|---:|---:|---:|
|26|`test_h2_review_only_offline_mode_is_not_legacy_ui`|0.005|0.000|0.004|0.000|0.000|

#### test_trip_urls.ExpandedURLs

|번호|메서드|전체|준비|본문|정리 및 기타|구조 변경 쿼리 합|
|---:|---|---:|---:|---:|---:|---:|
|27|`test_review_only_links`|2.701|0.000|2.521|0.180|1.382|

#### test_trip_urls.TripURLs

|번호|메서드|전체|준비|본문|정리 및 기타|구조 변경 쿼리 합|
|---:|---|---:|---:|---:|---:|---:|
|28|`test_migration_and_missing_schema`|2.867|1.994|0.521|0.352|2.291|
|29|`test_schema_matches_016`|1.877|1.552|0.011|0.315|1.600|

#### test_visit_count_views.CountOutputTest

|번호|메서드|전체|준비|본문|정리 및 기타|구조 변경 쿼리 합|
|---:|---|---:|---:|---:|---:|---:|
|30|`test_cli_requires_success_and_final_marker`|0.005|0.000|0.005|0.000|0.000|
|31|`test_incomplete_or_wrong_counts_fail_without_retry`|0.003|0.000|0.003|0.000|0.000|

#### test_visit_count_views.VisitCountViewsTest

|번호|메서드|전체|준비|본문|정리 및 기타|구조 변경 쿼리 합|
|---:|---|---:|---:|---:|---:|---:|
|32|`test_counts_and_review`|11.846|8.454|1.278|2.115|해당 없음|
|33|`test_live_counts`|9.879|5.208|2.590|2.081|해당 없음|

#### test_visit_mysql.VisitMySQLTest

|번호|메서드|전체|준비|본문|정리 및 기타|구조 변경 쿼리 합|
|---:|---|---:|---:|---:|---:|---:|
|34|`test_calendar_migration_and_rollback`|0.574|0.355|0.143|0.077|0.358|
|35|`test_order_rollback_after_save`|1.524|0.806|0.618|0.099|1.130|
|36|`test_personal_calendar_transfer`|0.638|0.410|0.129|0.100|0.410|
|37|`test_score_migration_rollback`|0.829|0.424|0.317|0.087|0.644|
|38|`test_score_partial_ddl_recovery`|3.430|0.413|2.938|0.079|3.095|
|39|`test_visit_details_migration`|0.744|0.439|0.219|0.086|0.533|

### 권장 처리 순서와 승인 경계

1. 우선 동일한 그룹 제한 안에서 워커 시작·서버 준비·시험별 시작과 종료·정리 시각을 항상 남기고, 느린 경우에만 상세 상태를 기록하도록 실행기 계측을 별도 승인받는다. 300초를 넘기면 기존대로 실패 처리한다. 시험을 여러 그룹으로 쪼개 제한을 새로 주거나 자동 재시도하지 않는다.
2. 재현 진단은 격리 환경에서 동일한 준비 작업의 실행 시간과 디스크 쓰기 지연·CPU 부하를 함께 수집한다. 복구본에서 먼저 공통 서버 기동, 018 픽스처, 두 독립 CLI 서버 기동을 분리해 비교한다. 전체 회귀 반복은 보류한다.
3. 반복 초기화 병목이 확인되면 매 시험에서 검증 대상이 아닌 준비용 SQL만 준비 비용 절감 후보로 검토한다. 독립 스키마, 실제 009~019 적용 및 롤백 검증, 독립 서버·파이프와 CLI 종료 검증을 사용하는 시험은 해당 목적을 보존한다. 스키마 공유, 영속성 설정 완화, 테스트 제외, 제한 연장은 제안하지 않는다.
4. 본 조사에서는 실행기·제품·테스트 파일을 수정하지 않았다. 포트 보완 유지, 6-1 재착수 및 후속 변경 승인 대기.

## 실행 시간 계측 승인 이후

[regression_timing.py](../../../tests/regression_timing.py)의 mark가 UTC 시각과 단조 증가 시계로 잰 소요 시간을 즉시 출력한다. [실행기](../../../tests/run_regression.py)의 각 unittest·독립 Edge 사례, 공통 MySQL, [방문 횟수 VIEW 시험](../../../tests/test_visit_count_views.py)의 별도 서버 기동과 정리를 구분한다. END는 구간 종료를 의미한다. 합격 여부는 기존 결과 검증과 종료 코드로 확인한다. 마이그레이션 300초 제한, 독립 DB, 단언은 유지했다. 초기화 최적화는 수행하지 않았다. [간헐적 시간 초과](../16-debt.md)는 원인 미확정이다.

|단계|측정 결과와 증빙|
|---|---|
|계측|[실행기 자체 검사](06-logs/runner-timing.log) 5개 통과|
|6-1|[응답 비교](06-logs/compare1-timed.log), [마이그레이션 39개](06-logs/migration1-timed.log) 114.114초, [현행 253개](06-logs/current1-timed.log) 218.773초 통과. [전](06-logs/timing1.sha256)·[후](06-logs/timing1-after.sha256)·[재개 시](06-logs/resume1.sha256) 동일|
|6-2|[응답·전환 비교](06-logs/compare2.log), [현행 253개](06-logs/current2.log) 181.562초, [마이그레이션 39개](06-logs/migration2.log) 61.435초 통과. [전](06-logs/stage2.sha256)·[후](06-logs/stage2-after.sha256) 동일|
|6-3|[비교](06-logs/compare3.log) 통과 후 [현행 253개](06-logs/current3.log)에서 메서드 2개에 걸쳐 하위 입력 12건 실패. [중단 대상](06-logs/stage3.sha256) 보존|
|복구|[172개 해시](06-logs/restored3.sha256)가 6-2 검증 후와 일치. [새 격리 DB 비교](06-logs/compare-restored3.log) 통과|

6-1에서 홈·탐색 진입점, 요청 보조 함수, 평점 표시와 기간 계산을 분리했다. 6-2에서 탐색·달력·통계의 요청과 응답, 연결 및 계산, SQL을 분리했다. dashboard_018.load_dashboard는 repositories.stats의 단일 구현을 다시 제공한다. gate 우선과 웹 우선으로 로딩해 기존 연결의 커서 사용, 조회와 prepare_reviews 각 1회, 추가 연결 0회, 판정 결과를 대조했다. 모의 연결의 실제 드라이버 접근과 미이동 경로 혼용을 tests/backend_connections.py에서 차단한다. 중간 비교는 28개 경로, 일반 모드 SQL·거래 기록 228개와 검토 전용 86개를 포함한다. 모든 쓰기 분기나 요청별 카운터의 전체 검증은 완료되지 않았다.

### 6-3 실패 원인 및 재개 조건

- test_countries.CountryModalTest의 test_invalid_unlimited_flag_does_not_write 6건과 test_invalid_visit_status_rejected_on_add_and_edit의 등록 6건이 실패했다. [오류 위치](06-logs/current3.log#L162-L171)는 당시 services/masters.py의 save_country와 repositories/masters.py의 lock_country_names다.
- 기준 app.py 784~798행은 등록 폼에서 master_018_values 검증 후 오류가 없고 한글 이름이 있을 때만 잠금을 요청한다. 수정은 852~891행에서 한글 이름 잠금을 먼저 요청하고 기존 행을 읽는다. 6-3에서 두 흐름을 합치며 등록에도 수정의 선행 잠금을 적용했다. 등록 거절 시험의 FakeCursor에 예정되지 않은 조회가 발생해 IndexError와 HTTP 500이 발생했다. 실DB에서도 불필요한 잠금 요청이 생길 수 있지만 동일한 500을 실제 DB에서 확인한 것은 아니다.
- 재개 시 등록과 수정의 잠금 시점을 구분하고, 잘못된 등록은 이름 잠금·저장 없이 원래 안내를 반환하는지 확인한다. 모의 응답 추가나 기대값 변경으로 우회하지 않는다. 기본 비교 자료에 국가 등록 오류 POST가 없어 현행 회귀에서 발견됐다. 해당 요청의 SQL 순서 비교를 보강할 필요가 있다.
- 6-3 이동분은 제거했다. 6-4~6-6, 양쪽 Python 최종 전체 회귀, 결함 주입, 최종 시나리오 증빙은 미완료다. Q1~Q4 유지. 개인 DB 변경, 커밋·푸시·병합, 7단계 착수 없음.

## 6-3 수정 및 재착수

[국가 입력 우선 검사](06-logs/country-priority.log)에서 기존 실패 12건을 포함한 2개 메서드의 18개 하위 입력이 모두 통과했다. 모의 응답을 추가하지 않았다. 6-3 분리 단위는 controllers/masters.py, services/masters.py, repositories/masters.py다.

|경로|기준 app.py|유지한 순서|
|---|---|---|
|국가 추가|784~819행|master_018_values 검증 → 오류가 없고 한글 이름이 있을 때만 이름 잠금 → 중복·지역 확인 → 등록 → 모달 주소 생성 → 확정|
|국가 수정|852~912행|한글 이름이 있는 POST는 이름 잠금 → 기존 행 조회 → 입력·중복·지역 확인 → 수정 → 확정|
|도시 추가|1172~1217행|입력 확인 → 소속 국가 잠금 → 이름 중복 잠금 조회 → 지역 확인 → 등록 → 모달 주소 생성 → 확정|
|도시 수정|1270~1344행|기존 행 조회 → 입력 확인 → 소속 국가 잠금 → 자신을 제외한 중복 잠금 조회 → 지역 확인 → 수정 → 확정|

[격리 DB 비교](06-logs/compare3-retry.log)에 잘못된 국가·도시 입력 POST 48건을 추가했다. 기준 SHA와 응답 및 SQL·거래 기록이 일반 모드 576건, 검토 전용 86건으로 일치했다. [현행 253개](06-logs/current3-retry.log) 212.824초, [마이그레이션 39개](06-logs/migration3-retry.log) 66.168초 통과. [실행 전](06-logs/stage3-retry.sha256)·[후](06-logs/stage3-retry-after.sha256) 해시 동일.

## 6-4 중단과 복구

검토·여행 거래 및 잠금 이동 후 [응답·SQL 비교](06-logs/compare4.log)와 [현행 253개](06-logs/current4.log)는 통과했다. [마이그레이션](06-logs/migration4.log)은 39개 중 38개 통과, 오류 1건으로 69.222초에 종료했다. 300초 초과와 별개다. [실행 전](06-logs/stage4.sha256)·[후](06-logs/stage4-after.sha256) 해시는 일치했다.

tests/test_018_access_guard.py의 test_transaction_boundary 중 isolation 하위 시나리오는 app.begin_018_write(c)를 직접 호출한다. 함수를 repositories/locks.py로 옮기면서 이 호출을 갱신하지 않아 AttributeError가 발생했다. 이후 FOR UPDATE, UPDATE, rollback 및 원래 값 확인까지 실행되지 않았다. 재개 시 직접 호출과 별칭·문자열 참조를 점검하고 같은 커서로 repositories.locks.begin_018_write를 호출해야 한다. 기존 단언을 유지한다.

6-4 변경 16개 파일을 복구했다. [복구본 175개 파일](06-logs/restored4.sha256)이 6-3 검증 후와 일치하며 [새 격리 DB 비교](06-logs/compare-restored4.log)가 통과했다. [복구본 마이그레이션 39개](06-logs/migration-restored4.log)도 cli·isolation을 포함해 통과했다. [복구 검증 후 해시](06-logs/restored4-after.sha256) 역시 동일하다. 이 결과는 이동 전 코드에 해당한다. 6-5·6-6, 양쪽 Python 전체 회귀 및 결함 주입은 미완료다. Q1~Q4와 간헐적 마이그레이션 시간 초과는 미해결이다.

## 6-4 재착수 및 통과

격리 수준 시험에서 repositories.locks를 locks로 불러와 locks.begin_018_write(c)를 호출했다. 검증용 커서와 후속 단언은 유지했다. 제품·테스트·마이그레이션·검증 도구의 직접 호출, import, 별칭 및 문자열 참조를 [이동 전](06-logs/refs-4-before.log)과 [이동 후](06-logs/refs-4-after.log)에 대조했다. 동적으로 만들어지는 이름은 정적 검사만으로 완전히 확인할 수 없다.

[기준 응답 비교](06-logs/compare4-retry.log), [마이그레이션 39개](06-logs/migration4-retry.log) 73.349초, [현행 253개](06-logs/current4-retry.log) 206.772초 통과. test_transaction_boundary의 cli와 isolation을 모두 실행했다. [전](06-logs/stage4-retry.sha256)·[후](06-logs/stage4-retry-after.sha256) 181개 파일 해시가 일치했다.

## 6-5 중단 및 복구

방문·링크 처리 이동 [전](06-logs/refs-5-before.log)·[후](06-logs/refs-5-after.log) 참조를 점검했다. [기준 비교](06-logs/compare5.log)에서 일반 모드 576건과 검토 전용 86건의 SQL·거래 이벤트가 일치했지만 이 입력에는 아래 오류 주입이 없었다. [현행 회귀](06-logs/current5.log) 206.632초, 253개 중 통과 251, 실패 2, 오류·Skip 0, 종료 코드 1. [전](06-logs/stage5.sha256)·[후](06-logs/stage5-after.sha256) 해시 동일. 이후 마이그레이션과 6-6은 실행하지 않았다.

|tests/test_visit_mysql.py의 VisitMySQLTest|격리 MySQL에서 주입한 1213 오류|기존 기대|6-5 응답|
|---|---|---|---|
|test_link_dates 309행|방문 기간을 하루로 줄일 때 trip_location_url UPDATE 직후|422|200|
|test_visit_details_race_and_rollback 344행|메모와 링크를 편집할 때 trip_location_url INSERT 직전|422|200|

두 요청 모두 X-Trip-Detail 값이 1이다. 복구본 app.py의 trip_locations는 잠금 오류 후 롤백하고 연결을 닫은 뒤 retry_notice=True로 다시 진입한다. 저장은 생략해도 1060행의 오류 판정은 실행하므로 JSON 오류와 422를 돌려준다. 이동본은 이 판정을 save_city_visit 안으로 옮겼다. read_locations에서 재진입 시 saving이 거짓이므로 판정을 건너뛰고 HTML 화면 응답으로 이어졌다. 클라이언트가 실패를 성공으로 해석할 위험이 있다. 두 시험 모두 응답 단언에서 멈춰 그 뒤의 DB 상태 단언을 통과했다고 볼 수 없다.

같은 구조로 이동한 국가 방문 trip_detail에도 동일 위험이 있다(복구본 768행, 별도 실패 관측 없음). 재개 시 양쪽 모두 저장 여부와 독립된 원래 위치에서 오류를 판정한다. 일반 폼의 재표시, 상세 JSON 422, 재저장 금지, 롤백·연결 종료와 후속 DB 단언을 유지하고 두 실패 시험을 먼저 확인한 뒤 전체 단계 검증을 다시 수행한다.

17개 파일을 복구했다. [복구 해시](06-logs/restored5.sha256) 181개가 6-4 통과본과 같다. Q1~Q4와 기존 시간 초과 원인은 미해결로 유지한다.

새 격리 MySQL에서 [복구본 기준 비교](06-logs/compare-restored5.log) 및 [현행 회귀](06-logs/current-restored5.log)가 통과했다. 두 실패 시험을 포함해 253개 통과(339.691초), 실패·오류·Skip 0건. [검증 후 해시](06-logs/restored5-after.sha256)는 복구 직후와 일치했다. 이 결과는 6-4 복구본에 한정된다. 6-5 재착수 승인 대기 중이다.

## 6-5 재착수 및 통과

services/visits.py의 read_detail과 read_locations에서 saving 조건 밖으로 상세 오류 판정을 옮겼다. 최초 저장에서 1205 또는 1213이 발생하면 rollback → close → controllers/visits.py에서 retry_notice로 재진입 → 새 연결로 여행 및 필요한 국가 자료 재조회 → 저장 생략 → 오류 판정 → finally에서 close → 응답 순이다. 일반 폼은 목록까지 다시 읽는다. 순서·평점·삭제·여행 링크의 별도 오류 분기도 검토했다. 이들은 같은 화면을 재호출하지 않는다.

- [이동 전](06-logs/refs-5-retry-before.log)·[이동 후](06-logs/refs-5-retry-after.log) 참조 대조. [이전 실패 2개](06-logs/priority5-retry.log) 우선 통과(2.594초). 응답 뒤의 메모·링크 및 방문 기간 단언까지 실행했다.
- [기준 응답 비교](06-logs/compare5-retry.log), [현행 253개](06-logs/current5-retry.log) 239.026초, [마이그레이션 39개](06-logs/migration5-retry.log) 135.280초 통과. [실행 전](06-logs/stage5-retry.sha256)·[후](06-logs/stage5-retry-after.sha256) 해시 일치. 우선 2개는 현행에 포함된다.
- [오류 순서 비교 8건](06-logs/retry-order.log). 기준 SHA와 작업본에서 국가·도시 추가 × 1205·1213 × 상세·일반 요청을 비교했다. 격리 MySQL 9.7.0에서 실제 INSERT 직후 예외를 주입했다. SQL과 위치 인수, 거래 종료·연결 순서, 응답 본문 및 상태가 모두 일치했다. 상세 4건 422, 일반 4건 200. 매 요청 후 별도 연결로 13개 테이블 전체 행이 최초 상태와 같음을 확인했다. 자동 증가 번호는 비교하지 않았다. 실제 잠금 대기는 현행 회귀의 부모 행 대기 시험에서 별도로 관측했다.

## 6-6 검증 도구 설정 오류와 복구

[전](06-logs/refs-6-before.log)·[후](06-logs/refs-6-after.log) 참조 중 app.get_connection 문자열은 옛 패치만 남기는 음성 검사용이다. [실행 오류](06-logs/six-backend_faults.log)는 신규 tests/check_backend_faults.py의 자식 프로세스가 DB_PASSWORD를 빈 문자열로 설정해 config.py의 필수 환경 검사에서 발생했다. 정상 대조군 import 단계에서 종료 코드 1. 제품 요청이나 결함 주입이 실행되지 않았다. 검출 성공으로 집계하지 않는다.

[실행 전](06-logs/stage6.sha256)·[후](06-logs/stage6-after.sha256) 동일. 6-5와 다른 파일은 신규 검증 도구 하나로 이를 제거한 [복구본 185개](06-logs/restored6.sha256)가 통과본과 일치했다. 재착수 시 비어 있지 않은 가상 값과 개인 환경 파일 비활성화, 실제 드라이버 차단을 함께 적용하고 정상 대조군부터 검증한다. 양쪽 Python 전체 회귀, 독립 Edge, 실행기 자체 검사 및 6-6 결함 주입 미완료. Q1~Q4 및 기존 기술 부채 유지.

새 격리 DB에서 [복구본 비교](06-logs/compare-restored6.log) 통과. [비교 후 해시](06-logs/restored6-after.sha256)도 동일하다. 6-6 수정 및 재착수 승인 대기.

## 6-6 재착수와 구조 검증

[실제 함수와 URL 목록](06-logs/structure6.log) · [호출·별칭·패치 참조](06-logs/refs-6-retry-after.log) · [설계서](05-mvc-design-plan.md)

기준 SHA의 app.py 2,698행이 134행으로 줄었다. 파일 이동을 포함하므로 제품 전체의 순감소량으로 해석할 수 없다. URL 규칙 27개와 화면 함수 25개를 유지하고 정적 파일 규칙을 포함한 28개를 대조했다. 아래 표는 승인 설계에 대한 구현 대응이다.

|설계|실제 구현 및 검증|
|---|---|
|R1 통계 조회 공유|repositories/stats.py에 load_dashboard를 한 번 정의한다. dashboard_018의 별칭과 같은 함수인지 검사했다. 웹·마이그레이션 양쪽 import 순서에서 gate의 기존 커서와 추가 연결 0회를 확인했다.|
|R2 패치와 격리|서비스는 db.get_connection을 조회한다. tests/backend_connections.py의 모의 드라이버 차단과 실제 MySQL 경합 시험을 구분한다. 옛 app.get_connection 문자열은 신규 음성 시험에서만 의도적으로 사용한다.|
|R3 책임과 호출|app.py에는 등록·공통 훅·오류 응답을 남겼다. controllers 6개, services 7개, repositories 8개 모듈(패키지 초기화 파일 제외)에서 계층 역참조와 상위 계층 SQL 실행 호출을 점검했다. 입력·기간 함수와 SQL을 분리했고 저장 중인 커서는 저장소로 넘긴다.|
|R4 거래·응답|[기준본 차이 검사](06-logs/sixr-backend_contract.log)에서 HTML·부분 응답·JSON·상태·이동 주소·Vary 및 SQL·거래 기록을 비교했다. 일반 576개와 검토 전용 86개 이벤트가 일치했다. [기존 비교](06-logs/sixr-legacy_cleanup.log)도 유지했다. 6-5의 8개 오류 비교는 별도 증빙이다. 입력별 비교 결과이며 가능한 모든 입력을 전수 비교한 것은 아니다.|
|R5 방문 책임|services/visits.py에 조회·저장·정렬·삭제·평점 판단을 유지했다. 방문 SQL은 repositories/visits.py, 링크 SQL은 repositories/links.py로 이동했다. [파일](../02-files.md) · [기능](../03-features.md) · [DB](../04-data.md) · [라우트](../13-routes.md) 상단에서 새 경로를 먼저 안내한다. 하단 사전 분석은 당시 SHA의 기록이다.|
|R6 화면 보존|기준 SHA 대비 templates·static 변경이 없다. DB 설정·가드와 마이그레이션 원본도 유지했다. JS·CSS 분리와 계산 스타일 비교는 7단계 범위다.|

### 검증 도구 재착수와 결함 주입

tests/check_backend_faults.py는 개인 dotenv 로딩을 끄고 비어 있지 않은 가상 설정을 전달한다. 모의 요청에서 PyMySQL 진입을 막고 추가로 소켓 연결 시도를 차단한다. 임시 복사본의 실제 모듈 경로를 확인한다. 정상 대조군이 먼저 통과해야 다음 변형을 실행한다. 의도한 실패는 정상 회귀 건수에 합산하지 않는다.

|검증|검출 결과|
|---|---|
|[신규 5종](06-logs/sixr-backend_faults.log)|대조군 종료 0. 옛 패치만 사용·별칭 복사 각 연결 차단, 추가 연결 2회, 조회 생략 0회로 검출. 격리 대상 불일치는 실행기 내부 함수를 가짜 드라이버로 검사해 호출 0회 확인. 5종 모두 자식 종료 1.|
|[기존 가드 등 21종](06-logs/sixr-legacy_faults.log)|대상·캐시·제약·검토·구형 환경 및 종료 신호 변형 검출.|
|[기존 변형 및 명단](06-logs/sixr-phase4_mutations.log)|실행기 product 분류 17종(테스트 변형 포함), observation 24종, 명단 오류 6종 검출.|
|[강제 종료](06-logs/sixr-coverage_faults.log) · [워커](06-logs/sixr-qa_guard.log)|고의 시간 초과 후 작업 객체 활성 0, 포트 닫힘, 하위 프로세스 및 임시 폴더 정리 확인. 명단 검사 재실행은 중복 합산하지 않았다.|
|[달력 검증](06-logs/sixr-calendar_qa.log)|이동 실패·정리 중 동시 오류·응답 누락 3종을 검출했다. 유휴 연결 대조군과 동시 요청 처리를 확인하고 Edge 5회 반복 통과. 최초 간헐 실패 원인을 확정하지 않았다.|

### 전체 회귀와 보존 기준

Windows, 실제 Edge, 격리 MySQL 9.7.0에서 순차 실행했다. 각 환경에서 tests/run_regression.py --mode 018-full과 tests/check_regression_runner.py를 사용했다. 별도 결함 주입과 강제 종료 검사는 Python 3.12.14에서 수행했다.

|환경 및 로그|현행 253회|마이그레이션 39회|구형 재현 12회|독립 Edge|실행기 검사|
|---|---:|---:|---:|---:|---:|
|[3.12.14](06-logs/full312.log)|177.427초|67.806초|15.400초|4/4|[5/5](06-logs/self312.log)|
|[3.14.5](06-logs/full314.log)|217.332초|59.859초|11.166초|4/4|[5/5](06-logs/self314.log)|

각 304회 통과, 실패·오류·Skip·누락 0건. 과거 원본 260개 목적을 이어받은 기준이며 재실행되는 ID가 있어 304회는 고유 메서드 개수와 다르다. 독립 Edge(city-period, detail-close, calendar-filters, travel-filters)와 실행기 검사는 304회 밖이다. [검증 결과](06-logs/verified6.log)에서 [6-0 기준](06-logs/baseline312.log)과 ID별 실행 횟수, 고정 171개와 별도 생성 16개의 시나리오 목록을 대조했다. [실행 전](06-logs/stage6-retry.sha256)과 [실행 후](06-logs/stage6-retry-after.sha256) 제품·테스트·템플릿·정적 자료 등 186개 파일의 SHA-256과 현재 작업본이 일치했다. 보고서와 실행 로그는 해시 대상 밖이다.

### 잔여 위험과 승인 경계

- Q1~Q4는 미해결이다. G-04의 교착 재현 분기는 정상 정책의 증명이 아니다. 기존 잠금 구현이 달라지면 관측 시험도 검토한다.
- 이번 마이그레이션은 300초 안에 끝났지만 과거 간헐적 시간 초과 원인은 미확정이다. DB 초기화 최적화는 수행하지 않았다. MySQL lower_case_table_names=1 환경이며 비ASCII DB 이름 및 타 서버 모드 호환성을 추가 입증하지 않았다.
- Edge 달력의 기존 간헐 실패와 travel-filters·detail-close 오류 은폐 위험을 유지한다. 동적 참조 전부를 정적 분석만으로 보장할 수 없다. [기술 부채](../16-debt.md)를 참조한다.
- 포트 재할당과 시간 계측은 별도 승인된 테스트 인프라 변경이다. 6-1~6-6 초기 중단 이력과 복구 증빙은 위에 보존했다. 개인 DB·물리 스키마·화면 파일 변경 없이 자체 검증을 마쳤다. 자체 검증 당시에는 Commit·Push 승인 대기 상태였다. 이후 QA 대상 f13bec3을 고정했다. main 병합 및 7단계는 진행하지 않았다.

<a id="qa6"></a>

## 독립 QA 조건부 승인 및 후속 보완

대상은 `f13bec3eae583befc7f4c226c032fe13a02a5985`다. 아래 클로 항목은 사용자가 전달한 독립 QA 본문과 추가 보고를 정리했다. 추가 보고는 기존 QA 기록을 보충한 것으로 추가 실행 횟수에 합산하지 않는다. 신규 제품 결함과 동작 차이를 발견하지 못했다는 판정이며, 이후 최종 재검토에서 조건부 승인이 해제됐다.

### 실행 주체와 환경

|구분|덱스 구현자 자체 검증|클로 독립 QA|
|---|---|---|
|환경|Windows, 실제 Edge, 격리 MySQL 9.7.0|Ubuntu 24.04.5 컨테이너, Chromium 158.0.8127.0, Node 24.24.0, MySQL 9.7.0. 양쪽 DB의 lower_case_table_names=1|
|Python 3.12.14 / 3.14.5|각 304회 통과. 위 원본 실행 로그 참조|각 018-full 304회(253+39+12) 실행·통과. 실패·오류·Skip 각 0건|
|독립 브라우저와 실행기|각 버전 Edge 4종 및 자체 검사 5/5|각 버전 Chromium에서 city-period, detail-close, calendar-filters, travel-filters 통과. 자체 검사 5/5|
|필수 조건|고정 171개·자동 16개를 별도로 대조|실행기 누락 검사 통과(누락 0). 두 집합을 별도로 세어 대조하지 않음|
|해시|실행 전후 186개 파일과 작업본 SHA-256 일치. Git 저장본은 96개 바이트 동일, 90개 줄바꿈 차이|클로가 186개 목록과 커밋 저장본을 대조했다. 96개는 바이트까지 동일했고 90개는 줄바꿈 정규화 후 일치했다.|

**클로의 직접 실행** · 백엔드 계약·결함·서버 검사, legacy 21건·QA 17건·coverage 24건의 결함 주입, 기준 대비 테스트 요청 1,402건 및 추가 입력 1,646건과 1,664건, DB 오류 주입 427건과 240건을 수행했다. 독립 구조 결함 주입 4종은 모두 검출했다. 모의 테스트 129건에서 실제 접속 0건을 확인했고 새 계층 커버리지를 91%로 보고했다. 커버리지 산식이나 각 입력 집합의 중복 여부는 추정하지 않는다. SQL 및 연결 종료 순서도 비교했다. 이 수치만으로 §8.2.1의 요청별 연결 시도·성공 수가 입증되지는 않는다.

**클로의 정적 대조** · 함수 이동 157개와 C·S·R 참조 304건, 계층 책임·의존성, 마이그레이션 gate의 import 계약, 사용자 가이드 링크 28개와 파일·함수·테스트 존재를 확인했다. 가이드의 실제 호출 흐름은 일부만 확인했다. 참조 304건과 회귀 304회는 별개다.

**Linux 호환 처리** · 저장소 밖이나 임시 사본에서 mysqld·mysql·mysqldump의 .exe 대체 스크립트를 사용했다. Windows 전용 옵션을 제거하고 named pipe를 Unix 소켓으로 바꿨다. CREATE_NO_WINDOW를 정의하고 Windows 전용 VIEW 시험의 Skip 조건을 해제했다. 작업 객체는 동작 없는 함수로, taskkill은 대체 스크립트로 바꿨다. Edge 경로는 Chromium에 연결했고 덱스 검사 스크립트 사본에서는 MySQL 경로를 바꿨다.

**보고서로만 확인한 범위** · 실제 Windows·Edge, Windows 작업 객체의 강제 종료·정리(check_coverage_faults의 force, check_qa_guard), check_calendar_qa·check_phase4_mutations·check_legacy_cleanup 스크립트 자체는 클로가 이번에 직접 실행하지 않았다. 개별 변형 실행과 묶음 실행기 검증을 구분한다. 과거 마이그레이션 300초 초과도 재현하지 못했고 원인은 미확정이다. 해당 항목 대부분은 원본 로그까지 확인하지 않고 구현 보고서 서술만 읽었다. 이를 독립 검증 통과로 계산하지 않는다.

### 보완 1 · 방문 저장 거래 경계

[설계서 §3.3 정정](05-mvc-design-plan.md#visit-boundary)과 [파일](../02-files.md)·[기능](../03-features.md)·[DB 안내](../04-data.md)에 반영했다. 기존 보고의 R5 설명은 서비스 내부에서 거래를 누가 여는지까지 구분하지 않았다. 최초 설계에서는 두 save 함수 각각이 거래 전체를 소유했다. 구현에서는 read_detail·read_locations가 GET과 저장 POST를 함께 조정한다. 부모 여행 잠금과 원본 조회가 입력 검증보다 앞서고, 오류 재표시는 같은 커서로 이어져야 하기 때문이다. save_country_visit·save_city_visit는 해당 연결을 받아 저장·검토 후 commit하고, 취소 시 저장 함수 또는 확인 함수에서 rollback한다. 상위 함수가 예외 분기와 finally의 close를 맡는다. 1205·1213 후 재조회에서는 저장을 생략해도 오류 판정을 거친다. [8개 비교 결과](06-logs/retry-order.log)가 이 동작을 뒷받침한다. 책임 배치의 차이를 문서에 남기고 제품 코드는 재분리하지 않았다.

### 보완 2 · §8.2.1 요청별 연결 횟수

**기존 증빙 판정** · 정상·실패 통계와 날짜 차단은 tests/test_dashboard_018_http.py, 검토 전용은 tests/test_018_independent_review.py:69, G-10은 tests/coverage_races.py:282~300, 서로 다른 여행 링크는 tests/test_trip_urls.py:247~261에 단언이 있다. [6-6 변형](06-logs/sixr-backend_faults.log)은 우회와 연결 추가·조회 생략 등을 검출한다. [오류 비교](06-logs/retry-order.log)는 8개 조건만 다뤘다. 기존 [기준 회귀](06-logs/baseline312.log)와 최종 로그에는 모든 요청의 개별 연결 횟수표가 없었다. 따라서 6-0에 전수 기록을 확보했다고 볼 수 없다. 이번에 고정된 두 SHA에서 사후 계측했다. 중간 이행본별 옛 경로와 새 경로의 혼재 상태는 소급해 검증하지 않았다.

**이번 덱스 계측** · Python 3.12.14, Windows, 격리 MySQL 9.7.0, 실제 Edge를 사용했다. 기준 a2fa622ca04429fc340c2931c01056398a3cd3b9와 QA 대상 f13bec3eae583befc7f4c226c032fe13a02a5985를 git archive로 각각 풀었다. 임시 사본만 사용했고 개인 .env 로딩을 비활성화했다. 현재 제품을 호출하는 current·migration·edge 그룹만 별도로 계측했다. 구형 고정 SHA만 실행하는 history 12회와 실행기 자체 검사, 다른 Python 환경은 재실행하지 않았다.

- 임시 실행기에서 테스트 ID와 이름 있는 scenario, 독립 Edge 케이스를 표시했다. Flask.wsgi_app에서 정적 파일 이외 요청의 시작 순번과 스레드, 방식·경로와 응답 코드를 기록했다. 쿼리 문자열·폼·인증 정보는 수집하지 않았다. 지정된 scenario가 없는 반복 입력은 같은 ID·방식·경로의 요청 순번으로 추적한다. 병렬 실행의 스레드 번호와 서로 다른 경로 간 도착 순서는 비교 키에서 제외한다.
- 임시 프로세스의 모듈 로딩 시 app.py·services·review_018.py·dashboard_018.py의 호출식에 관측 함수를 적용했다. 실제 호출 대상을 한 번만 호출하며 원래 반환값과 예외를 전달한다. old는 기준본의 직접 get_connection 호출, new는 QA본의 db.get_connection 호출이다. ok는 호출이 정상 반환한 횟수다. 모의 연결과 미리 연 연결 반환도 포함한다. driver는 HTTP 처리 중 해당 스레드에서 PyMySQL Connection.connect에 진입한 횟수다. 미리 연 연결·관리용 SQL·요청 밖 픽스처 생성은 포함하지 않는다.
- cursor·commit·rollback·close는 명시적 호출 기록이다. with 종료로 내부에서 닫힌 경우나 드라이버 내부 동작은 이 항목으로 세지 않는다. commit 기록은 시도다. test_edit_deadlock_rolls_back_and_preserves_input의 두 요청은 commit에서 1213을 발생시키고 rollback 후 원래 기간을 확인한다. 조회 함수 호출과 SQL 수 역시 구분한다.
- 최초 기준본 migration은 임시 폴더 기준으로 git archive가 db.py를 찾지 못해 legacyGuard에서 [오류](06-logs/connections-base-migration-path-error.log)가 발생했다. [해당 요청](06-logs/connections-base-migration-path-error.jsonl)은 집계에서 제외했다. GIT_DIR과 GIT_WORK_TREE로 원 저장소 객체 위치 및 임시 사본 루트를 지정해 원래 SHA와 파일 검증을 유지하고 해당 그룹부터 다시 실행했다.

|실행군|기준본 요청 및 실행 로그|QA 대상 요청 및 실행 로그|
|---|---|---|
|current|[요청](06-logs/connections-base-current.jsonl) · [실행](06-logs/connections-base-current.log)|[요청](06-logs/connections-qa-current.jsonl) · [실행](06-logs/connections-qa-current.log)|
|migration|[요청](06-logs/connections-base-migration.jsonl) · [실행](06-logs/connections-base-migration.log)|[요청](06-logs/connections-qa-migration.jsonl) · [실행](06-logs/connections-qa-migration.log)|
|edge|[요청](06-logs/connections-base-edge.jsonl) · [실행](06-logs/connections-base-edge.log)|[요청](06-logs/connections-qa-edge.jsonl) · [실행](06-logs/connections-qa-edge.log)|

### 요청별 대조 결과

[요청별 대응표 CSV](06-logs/connections-pairs.csv) · 각 수치는 버전당 건수다. 기준본과 QA본은 같은 횟수다. 정적 파일이 아닌 Flask 요청만 세므로 테스트 메서드 수, 클로의 별도 비교 1,402건과는 집합이 다르다. city-period는 서버 없이 실행되므로 해당 Flask 요청은 없다.

|그룹|요청|연결 0회|1회|2회|시도 합계|정상 반환|드라이버 진입|
|---|---:|---:|---:|---:|---:|---:|---:|
|현행|1,123|90|1,023|10|1,043|1,038|562|
|마이그레이션|132|11|121|0|121|51|120|
|독립 Edge|177|6|171|0|171|171|171|
|합계|1,432|107|1,315|10|1,335|1,260|853|

- 테스트 ID·명명된 시나리오·HTTP 방식·경로별로 요청을 시작 순서대로 대응시켰다. 같은 키로 반복된 요청도 한 행씩 보존했다. 기준본은 (old 1,335, new 0), QA본은 (old 0, new 1,335)이다. 호출 경로 이름만 통일한 뒤 각 쌍의 상태 코드와 관측 이벤트 순서가 일치했다. 10건은 첫 rollback → close 후 두 번째 연결을 열고 다시 닫았으며, 두 번째 저장은 없었다.
- 순서가 바뀐 동시 요청 두 세트는 따로 대응했다. test_l1_same_destination_concurrent_life_and_work_cannot_skip_review에서 처음 성공한 여행은 기준본 1, QA본 2였다. 409를 받은 반대 여행만 후보 확인 뒤 다시 제출했다. 따라서 처음 성공·충돌·확인 재제출로 짝지었다. test_city_order의 retry_pair는 같은 URL에서 200과 409의 선후가 바뀌어 응답별로 짝지었다. 원래 경로와 순번은 CSV에 남겼다. 이들 요청도 모두 시도·성공 각 1회다. 동시 실행의 승자나 스레드 번호가 같다는 뜻은 아니다.

|§8.2.1 지정 사례|기준본과 QA본에서 확인한 결과|
|---|---|
|test_ac04_typed_dashboard_recovery|오프라인 시도 1·반환 0·조회 0, 503. 이어지는 정상 요청 두 건은 각각 시도·반환·load_dashboard 1, 200|
|test_padded_sentinel_is_rejected_before_trip_write|추가와 수정 모두 422, 연결 0|
|test_h2_review_only_offline_mode_is_not_legacy_ui|검토 GET 연결 1·load_reviews 1. 이어지는 세 차단은 각각 503, 연결 0|
|test_review_delete_race|국가·도시 각각 after_lookup 409 (조회 1·저장 0), after_commit 422 (0·0), review_first 303 (1·1)|
|test_empty_lists_read_before_parallel_inserts|여행 1·2 각각 POST 연결 1, load_trip_urls 1. QA본의 observed 명단과 장벽 단언도 통과|

이 비교는 두 고정본의 실행 증빙이다. HTTP 밖에서 이뤄진 직접 DB 호출이나 모든 가능한 입력의 동일성까지 보증하지 않는다. 기존 Q1~Q4와 기술 부채, 마이그레이션 시간 초과의 원인 미확정 상태를 유지한다. 제품·테스트 원본은 바꾸지 않았다.

<a id="phase6-close"></a>

## 6단계 최종 승인 및 종료

클로가 조건부 승인을 해제했고 챗이 6단계를 최종 승인했다. 제품·테스트 기준은 `f13bec3eae583befc7f4c226c032fe13a02a5985`, 보완 문서와 계측 증빙의 최종 재검토 기준은 `4150be63279f300db5283142cfad734cb6ca6bba`다. [설계서 §3.3의 거래 소유 변경](05-mvc-design-plan.md#visit-boundary)을 확정했다. read_detail·read_locations가 연결과 거래 범위를 관리하고 save_country_visit·save_city_visit가 전달받은 연결에서 저장과 성공 확정을 맡는다. [파일 안내](../02-files.md)와 [저장 호출 경로](../13-routes.md)에 반영했다.

**해시 대조** · 덱스의 회귀 실행 전후 작업본 186개는 SHA-256이 일치했다. 클로의 독립 대조에서 Git 저장본 96개는 원본과 바이트까지 동일했고 나머지 90개는 CRLF와 LF 차이를 정규화한 뒤 일치했다. 줄바꿈 외 내용 차이는 없었다.

**계측 재현성** · [요청별 대응표](06-logs/connections-pairs.csv)와 위의 원시 로그로 두 고정본의 요청별 횟수를 다시 대조할 수 있다. 계측에 사용한 임시 실행기와 호출 관측·짝짓기 스크립트는 저장소에 포함되지 않았다. 기본 회귀 실행만으로 같은 표를 다시 생성할 수 없으며 재계측하려면 위 방법에 따라 관측과 대응 처리를 다시 구성해야 한다. 스레드 번호와 경합 승자, 요청 순번은 달라질 수 있다. 중간 이행본별 호출 횟수와 수집하지 않은 입력 본문은 이 자료로 복원할 수 없다.

**인계 사항** · [Q1~Q4와 기존 기술 부채](../16-debt.md)는 미해결이다. G-04의 잠금 구현 의존성, 마이그레이션 300초 초과와 Edge 달력 최초 간헐 실패의 원인 미확정, travel-filters·detail-close의 오류 은폐 위험을 유지한다. DB 이름·서버 모드 및 클로의 Linux·Chromium 검증 한계는 위 기록과 같다. 종료 작업은 문서에 한정했으며 추가 회귀를 실행하지 않았다. main 병합과 7단계 착수는 별도 승인을 기다린다.
