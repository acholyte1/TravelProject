# 020 4-1 · 017 실행 경로 제거 설계

**R1~R5 최종 승인 · R1 안전 가드 범위 조정 승인 · 독립 설계 리뷰 종료**

기준 `refactor/020-03-coverage` @ `4fab209fff6b7385df0a205c8375ed8019941eee`

작업 브랜치 `refactor/020-04-legacy-cleanup`. 행 번호는 기준 커밋 기준이다. Git 추적 파일, Python 구문 트리, 테스트 명단 및 고정 커밋의 db.py를 정적으로 대조했다. 실행 결과는 [3단계 승인 기록](03-coverage.md#final-approval)을 인용한다. 이번 조사에서 앱 실행, DB 접속, 테스트 및 결함 주입은 하지 않았다.

[1. 전환 경계](#flow) · [2. 제품 분류](#code) · [3. 데이터](#data) · [4. 검증 대응](#tests) · [5. 순서와 복구](#steps) · [6. 자동 가드](#guard) · [7. 격리](#isolation) · [8. 날짜](#dates) · [9. 변경 순서](#order) · [10. 결함](#defects) · [11. 리뷰](#review) · [기술 부채](../16-debt.md) · [전체 목차](../00-index.md)

<a id="flow"></a>
## 1. 왜 두 경로가 있고 어디까지 없앨 수 있는가

[018 전환 인계](../../018-implementation.md) 15행은 원본에서 017을 운영하는 동안 복원본에 새 컬럼을 추가하고 중복을 검토하도록 했다. 여행마다 기본 목적을 저장하기 전에는 그 컬럼을 읽는 SQL 자체가 실패한다. 그래서 예전 조회·저장 코드를 남기고, 변환이 시작된 DB에는 구버전 쓰기를 막았다. A는 두 실행 경로와 회귀 비용, B는 이 전환 경계, F는 같은 이름의 과거 저장값과 현재 계산값을 혼동할 위험이다.

**제안** 018 전환이 끝난 DB만 현행 일반 실행 대상으로 한다. 옛 DB를 변환하는 절차와 옛 프로그램의 동작 증명은 독립 보존한다. 017 당시 제공하던 화면·업무 기능은 018 경로에서 계속 제공한다. 개인 DB의 실제 전환 상태는 확인하지 않았다.

```mermaid
flowchart TD
  A[현재 앱 초기화] --> R{REVIEW_ONLY가 1인가}
  R -->|예| M[static 및 중복 검토 허용 / 그 외 503]
  R -->|아니오| E{ENABLED가 1인가}
  E -->|아니오| L[017 SQL 및 dashboard.py]
  L --> B[db.py에서 변환 흔적 확인 후 거부 또는 연결]
  E -->|예| N[018 SQL 및 dashboard_018.py]
  T[목표 앱 초기화] --> S{REVIEW_ONLY가 1인가}
  S -->|예| U[일반 요청 503 / 정적 파일 통과]
  S -->|검토 전용의 검토 요청| W[구조와 data 기록 확인]
  W -->|통과| X[검토 조회와 결정 저장]
  S -->|아니오| G[구조와 data 기록 확인]
  G -->|통과| N
  W -->|실패| Z[업무 접근 차단]
  G -->|실패| Z
  N --> P[purpose_018 및 review_018]
  N --> D[dashboard.py 공통 계산]
  N --> V[목적 및 집계 VIEW]
  N --> J[Jinja 화면과 부분 응답 및 JS]
  H[회귀 실행기] --> F[고정 SHA 격리 017]
  H --> C[현행 코드와 격리 전환 검증]
```

[app.py](../../../app.py) 12–48에서 Flask는 가져오기 시점에 설정을 저장한다. [db.py](../../../db.py) 10–34는 연결 때 환경을 다시 읽는다. 따라서 테스트에서 Flask 설정만 바꾸면 두 판단이 다를 수 있다. 현재 두 값 모두 1이어도 요청 차단이 먼저다. 0·미설정·기타 문자열은 각 플래그에서 거짓이다.

|입력|기준 동작|목표 및 검증|
|---|---|---|
|검토 꺼짐, ENABLED=1|018 일반 사용 및 검토|이 동작을 기본값으로 고정한다.|
|검토 꺼짐, ENABLED 미설정 또는 0|017 선택. 연결 시 migration_018_state 테이블 또는 trip_list.trip_type 컬럼이 있으면 MigratedDatabaseError|옛 변수를 읽지 않는다. 미설정·0·1에서 같은 018 응답과 저장 결과를 비교한다. 구 DB 자동 변환이나 017 복귀는 없다.|
|검토 켜짐, ENABLED 값 무관|review_only_018가 static과 review_visits_018만 통과시킨다.|일반 GET·POST 503을 DB 접근 전에 확인한다. /dashboard/reviews GET 200, 유효한 결정 POST 303과 실제 검토 상태 변경, 정적 파일 200을 확인한다.|

검토 전용은 일반 작업을 차단하되 검토 결정을 저장할 수 있다. `review_visits_018`(291–322)의 양쪽 플래그가 모두 꺼졌을 때만 적용되는 진입 제한을 제거한다. 검토 모드가 꺼진 일반 018에서도 검토가 가능해야 한다. `reject_new_special_dates`는 일반 POST와 URL 배열의 특수 날짜 422를 보존한다. 기존 ENABLED=0 검토 조합에서는 이 필터가 꺼져 있었다. 전환 후에는 검토 전용에서도 활성 018의 날짜 검사를 적용한다. §8 참조.

### 설정 참조 전수 대조

`git grep -in TRAVEL_018_ENABLED` 기준 17파일 33행이다. 한 행 안의 반복은 한 번으로 센다.

|위치|처리|
|---|---|
|app.py 14,30 · db.py 20|제품 참조 제거. REVIEW_ONLY 환경 읽기는 app.py 15에 유지한다.|
|tests/run_regression.py 148,233 · tests/check_regression_runner.py 48|고정 버전 전용 설정과 현행 검증 분리. §4 참조.|
|tests/check_coverage_faults.py 98 · check_qa_coverage.py 83 · check_qa_mutations.py 53|현행 주입용 환경에서 ENABLED 강제 활성화 제거. 격리·검토 해제는 유지한다.|
|tests/test_018_expand_mysql.py 74,184,188,217,241,268,328,359,418,458 · test_018_independent_review.py 67 · test_dashboard_018_http.py 11,23 · test_trip_countries.py 100,114 · test_trip_urls.py 77,360,401,421|§4의 ID별 전환.|
|README.md 99 · docs/020/07-operations.md 15|구현 시 현행 실행 안내 및 주변 모드 표·복원 설명 갱신. README 167–169의 전환 인계는 과거 절차로 구분한다.|
|docs/018-implementation.md 15 · docs/020/reports/02-test-transition-plan.md 22,511|이력 원문 유지.|

config.py, .env.example, 추적된 시작 스크립트·JS에는 같은 키가 없다. 로컬 환경 파일·외부 서비스 설정은 조사 밖이다. 4단계 구현 후에는 과거 기록, 본 설계, 고정 버전 실행 및 무시 여부 검증에만 참조를 허용한다.

<a id="code"></a>
## 2. 소스별 제거·유지 경계

### app.py의 typed_018 관련 71개 행

아래는 함수 안의 위치다. 참 분기의 기능과 나머지 조건은 남긴다. 예컨대 `saving and typed_018()`은 saving일 때만 실행하고 `typed_018() or ...`인 2434행은 항상 실행한다. 조건문 전체를 일괄 삭제하면 저장·잠금이 사라진다.

|함수와 행|조치와 영향|
|---|---|
|typed_018 29–30, purpose_context 35,37,38, reject_new_special_dates 48, valid_visit_statuses 112|호출처 정리 후 모드 함수와 템플릿 플래그 제거. PURPOSE_LABELS 및 TRIP·WORK·LIFE·PICK 필터 유지. 61 부근 STAY·WANT 전역 라벨은 Jinja 포함·매크로에서도 현행 라벨이 전달됨을 확인한 뒤 제거.|
|dashboard_page 220, review_visits_018 293|dashboard_018에서만 가져온다. 일관된 조회 시점, 필터 검증, 전체·부분 응답과 검토 저장 유지.|
|calendar_page 358,362,364,370,372 · travel_search 604,625|trip_type과 두 목적 VIEW 조인, vc.representative_status 별칭 유지. 달력과 탐색기 JSON에서 필드 누락 방지.|
|add_country 802,826 · edit_country 897,901,918,939,1029|옛 입력 해석·물리 횟수 갱신 SQL 삭제. 지도 코드, 희망, 지역, 중복 잠금, 오류 시 재표시 유지. countries 658–731의 country_region_view는 현행 경로다.|
|locations 1079,1117,1160 · add_location 1244,1258,1276 · edit_location 1369,1373,1392,1406,1426|대표 상태 정렬·필터·표시와 pick_yn 저장 유지. 옛 상태 검사와 직접 저장 제거. 국가 잠금과 중복 검사 순서 보존.|
|load_timeline 1571,1590 · country_delete_block 1716 · score_visit 1767|목적 및 부모 ID 조회 고정. 하위 도시 삭제 차단과 평점 저장 시 목적 검사 유지. 삭제 동작까지 저장 검사로 묶지 않는다.|
|delete_trip_visit 1856,1865 · delete_trip 2839|거래 시작과 목적지 잠금 유지. 평점·링크·방문 삭제, 충돌 응답과 롤백 대조.|
|trip_detail 2035,2040,2068,2081,2109,2141,2149,2156,2185,2196|국가 방문의 목적·기간·대상 변경과 검토 재판정, 자식 처리, FK 오류 1451·1452 처리 유지.|
|trip_locations 2281,2321,2339,2358,2392,2413,2434,2445,2448,2484,2521|부모 선택과 기간 검사, 목적 상속, 메모·링크·정렬·검토 유지. 2362의 폼 키 유무는 실제 입력 구분이므로 유지.|
|add_trip 2653,2668,2677 · edit_trip 2715,2719,2722,2738,2739,2754,2760|기본 목적과 TRIP·WORK 날짜 필수, LIFE·PICK 예외 및 POST 전용 FOR UPDATE 보존.|

`begin_018_write`(1931)의 READ COMMITTED, `lock_018_destinations`(1938)의 정렬된 고유 ID, `lock_018_trip_destinations`(1946), `visit_purpose_input`(1953), `check_018_reviews`(1958)는 현행 기능이다. 호출 순서·커밋 경계·재시도 정책을 바꾸지 않는다. `parse_unlimited_visit`(115)와 옛 폼용 임시값은 오류 재표시까지 참조가 사라진 후 제거한다.

### 통계와 간접 의존성

- [dashboard_018.py](../../../dashboard_018.py) 4–13은 [dashboard.py](../../../dashboard.py)의 DURATION_LABELS(7), YEAR_METRICS(8, BASE_YEAR_METRICS로 별칭), valid_range(68), date_years(77), days_in_year(87), duration(95), percent(99), mean(103), highlight(225)를 가져온다. days_in_year → overlap_year(73) → valid_range 및 highlight → duration·valid_range도 유지한다. tests/test_dashboard.py 7은 percent를 직접 사용한다. 공통 코드는 파일을 옮기지 않는다.
- dashboard.py의 구형 STATUS_LABELS(6), load_dashboard(18), open_ended(63), matches_year(83), with_visit_timing(107), first_visit_groups(147), revisit_count(173), ranking(183), rating(212), build_dashboard(275 이하)는 구형 진입점 제거 후 함께 삭제한다. 남은 함수의 Counter·defaultdict·date·Decimal·ROUND_HALF_UP 사용을 각각 확인한다. dashboard_018의 동명 함수와 STATUS_LABELS·YEAR_METRICS, purpose_018의 집계는 보존한다.
- [calendar_view.py](../../../calendar_view.py) build_month 19,33 및 app.py group_trip_cities 1685의 키 누락·NULL 처리는 입력 형태에 따른 보완 로직으로 유지한다. 모드 분기와 구분한 상세 조건은 §9에 기록한다.

### 화면과 동적 참조

Jinja는 서버가 HTML을 만드는 도구다. context_processor가 제공하는 typed_018을 먼저 지우면 미정의 값이 거짓으로 평가되어 옛 화면이 노출될 수 있다. 다음 13개 템플릿의 조건을 먼저 접는다. 전체 로드와 부분 교체를 모두 확인한다.

|templates/ 아래 위치|제안|
|---|---|
|countries/_form.html 20, locations/_form.html 30|수동 상태·무제한 입력 제거. PICK과 국가 지도 코드, 검증 실패 시 입력 복구 유지. static/css/archive.css 146,155의 .unlimited-visit-check는 동적 삽입까지 참조가 없을 때만 제거.|
|countries/list.html 85, _detail.html 11, _cities.html 28 · locations/list.html 96, _detail.html 17|∞와 유한 횟수 표시 유지.|
|trips/_form.html 12,29,34 · _info.html 4 · detail.html 26,121,124,135,165,175,176 · locations.html 39,73|기본 목적·개별 목적·부모 선택과 표시 유지. 과거 날짜 required 속성을 남기면 LIFE·PICK 제출이 막힌다.|
|dashboard.html 41–46 · _dashboard_results.html 37,40,54,98,105,106|현행 지표·지도·ECharts 5.6.0·world-map.js·dashboard-world-map.js 로딩 유지. static/js/dashboard.js 43–64의 메타데이터 부재 처리는 연결 오류 복구에도 쓰인다. window.mountDashboardMap 호출과 부분 갱신 유지.|
|018_maintenance.html 5–6 · dashboard_reviews.html 5|REVIEW_ONLY 안내와 링크 유지. 검토 중 보이는 017 문구도 화면 불변 원칙상 유지. 일반 가드 전용 문구는 도달 경로가 없어질 때만 제거.|

static/js/travel.js 38–39의 STAY·WANT 라벨과 248의 비 LIFE 무제한 문구는 옛 응답 전용 후보다. 62의 statusClass, 226·295의 대괄호 동적 조회, 248의 Y/숫자/0 표시를 각각 대조한다. 018 VIEW가 보장하는 응답 외 외부 입력이 있으면 지우지 않는다. JS 파일 통째 삭제 대상은 없다. Flask의 문자열 endpoint, url_for, Jinja include, 테스트의 patch 문자열 및 tests/check_qa_mutations.py 51의 원문 치환도 참조로 취급한다.

<a id="data"></a>
## 3. DB 접근과 전환 이력

|대상|실제 역할과 처리|
|---|---|
|db.get_connection|018 활성에서는 현재도 옛 가드 쿼리와 사전 rollback을 건너뛴다. 현행에서 이 분기와 전용 예외 MigratedDatabaseError, app.py의 migrated_database_error 처리기를 함께 제거한다. 연결 옵션·호출자 rollback/close·일반 오류 처리는 보존한다.|
|country_list·location_list의 물리 visit_count, unlimited_visit_yn|옛 INSERT·UPDATE는 무제한이면 NULL과 Y를 짝지었다. 현행 INSERT는 두 컬럼을 생략하고 UPDATE도 기존 값을 보존한다. DEFAULT·CHECK·과거 값 및 전환 손실 검사를 그대로 둔다. 테스트 test_country_edit_preserves_unlimited, test_location_edit_preserves_unlimited, test_legacy_unlimited_loss_is_explicit_block_or_ack를 유지한다.|
|[018_summary_views.sql](../../../migrations/018_summary_views.sql) 22–68|도시·국가별 실제 목적 TRIP/WORK/LIFE의 서로 다른 trip_id를 센다. 두 visit_count_view는 LIFE에 Y·NULL, 나머지에 N·실제 횟수를 돌려준다. 물리 무제한 값을 직접 읽지 않는다. 같은 이름의 VIEW 결과는 화면·검색·필터에 필요하다.|
|물리 visit_status와 표시용 visit_status|실제 목적이 있으면 LIFE > WORK > TRIP 순이다. 없으면 물리 WORK/TRIP을 보완값으로 쓰고 그 다음 희망을 본다. 국가에는 하위 도시 희망도 반영된다. country_region_view의 별칭과 dashboard_018.load_dashboard 17,19의 legacy_status를 남긴다. master_status 41–48, build_dashboard 152–176에서 연도 또는 여행 지정 시 사전 보완을 배제한다. 전체 기간과 선택 범위를 일괄 통합하지 않는다.|
|전환 절차|scripts/migrate_018_expand.py의 apply_expand·create_review_tables, migrate_018_data.py의 migrate_data·backfill_city_parents·create_views, migrate_018.py의 gate·contract·main 및 과거 SQL·019 링크 설치 순서 검증을 보존한다. gate도 dashboard_018.load_dashboard와 review_018.prepare_reviews를 사용한다.|

**운영 경계** 배포 전 데이터 검증과 §6의 자동 구조 검사를 분리한다. 기존 가드는 반대 방향만 차단하므로 새 가드 검증을 통과하기 전에 제거하지 않는다. 물리 컬럼 폐기 및 자동 변환은 제외한다.

<a id="tests"></a>
## 4. 테스트와 실행기 대응

[명단](../../../tests/regression_ids.json)과 [실행기](../../../tests/run_regression.py)를 대조했다. ID는 변경하지 않는다. 원본 260개는 234+21+5이며 실행 횟수에는 추가·교차 검증이 들어간다.

|실행군|현재 → 목표|목적과 변경|
|---|---|---|
|current + current_extra|234+19 → 253|기존 현행 코드 수집 275개 중 선택. 옛 플래그 없이 018 기능과 3단계 55+6 필수 하위 시나리오 유지.|
|migration + migration_extra|21+1 → 22|같은 현행 트리에서 전환 전 데이터·중단·검토·019 순서 검증. 아래 legacyGuard만 옛 모듈 사용.|
|history + history_extra|5+7 → 12|원본 트리 260개 수집 후 12개 선택. 5개 전용과 7개 교차 실행을 유지한다.|
|기존 기준|287개 보존|§6 신규 검증을 별도 가산한다. Edge 4종·자체 검사 5건 및 하위 시나리오는 별도다.|

### 실행기 변경 설계

1. worker 230–255의 임시 디렉터리, private_mysql 접속 제한, 작업 객체 정리와 실행 시간 상한을 유지한다. 현행·마이그레이션·Edge는 환경에서 ENABLED를 제거하고 REVIEW_ONLY=0으로 새 프로세스를 시작한다. history만 `BASE=c41b8a09d2574fc1622bb286c2f3e5fe1cc7e499`의 git archive를 풀고 ENABLED=0을 넣는다. ZIP 커밋 주석, 실제 app 및 테스트 경로를 확인한다. 기준 객체가 없거나 잘못되면 오류 종료한다.
2. run_methods 188–212와 RequiredResult.startTest 146–152에 실행군 정보를 명시적으로 전달한다. 옛 앱에서만 typed_018()이 거짓인지 검사한다. 현행에서는 앱 경로와 옛 설정·함수 부재, 검토 해제 여부를 확인하고 018 실제 목적·조회 단언을 병행한다. 시작·테스트별·종료 검사를 유지하며 208의 로그도 군별로 기록한다. 검토 전용 테스트 내부의 임시 설정은 종료 시 복원한다. unittest 수집·선택·성공 명단 및 하위 시나리오 비교를 그대로 둔다.
3. **legacyGuard 이관** — test_018_expand_mysql.py 177–198의 구형 검증은 §7의 별도 프로세스에서 수행한다. 현행 프로세스에 옛 db.py를 가져오지 않는다. migration 단독 실행에도 BASE 객체가 필요하다.
4. 여기서 gate 참·거짓은 CLI용 함수를 테스트가 직접 호출한 결과다. 일반 앱 가드가 읽는 값이 아니다. 같은 테스트의 reviewGate는 현행 앱에서 REVIEW_ONLY만 켠다. gate 거짓 → 검토 GET 200·일반 조회/쓰기 503 → 결정 POST 303 → gate 참을 검사한다. 두 이름은 regression_ids.json 351–352와 coverage_contract.py 35에 유지한다. 둘 중 하나라도 빠지면 실패다. history 12개에 이 메서드를 중복 추가하지 않는다.
5. check_regression_runner.py의 RunnerChecks.test_unittest_results 43–73은 모의 앱과 실행군 전달만 바꾸고 잘못된 모드·결과 거부를 검증한다. test_inventory, test_edge_completion, test_edge_errors_propagate, test_parent_rejects_incomplete_or_failed_worker도 유지한다. 기존 8개 등록 보호와 3단계 61개, verify가 두 URL 메서드에서 생성하는 별도 16개 조합을 대조한다. 자동 생성분의 고정 명단 밖 위험은 [3단계 기록](03-coverage.md#final-approval)에 남긴다.

### 변경 영향을 받는 기존 ID → 동일 ID

아래 행은 tests/ 아래 모듈의 설정 참조 위치다. 77행은 공통 setUp, 401·421은 check_link_types를 뜻한다. 별도 표시 없는 나머지 ID는 기존 실행군과 단언을 그대로 유지한다.

|파일·위치|보존할 검증 목적과 대체 방식|
|---|---|
|test_018_expand_mysql 74,217–418|준비 중단·검토, M2 기간 변경 롤백, M3 목적 재시도, 부모 자동 연결·희망·평점, L1 별도 여행 병행과 같은 대상 경합, 메모·URL·순서·달력 검증. True 강제만 제거하고 실제 연결 패치·동기화와 최종 DB 단언 유지.|
|같은 파일 184,188,458 및 test_018_independent_review 67|위 이중 검증과 공통 관측 연도가 없는 LIFE 결정 무변경, 일반 UI 차단을 보존한다. False 패치 없이 검토 설정만 전환한다.|
|test_dashboard_018_http 11,23|공백 포함 특수 날짜 저장 전 422, 통계 장애 복구. 강제 설정 제거 후 연결 미호출·복구 단언 유지.|
|test_trip_countries 100,114|명시·자동 부모 기간 외 도시 거부와 하위 날짜 제외 금지. 모드 데코레이터만 제거한다.|
|test_trip_urls 77|기존 016+019 준비 후 expand_url_fixture를 항상 수행한다. 누락 스키마·검증·동시 저장·부분 실패 롤백·삭제 경합 등 각 메서드의 데이터 준비 순서와 단언은 유지한다.|
|test_trip_urls 360,401,421|깊은 JSON 거부와 무쓰기, 두 종류 목적 VIEW × 네 목적의 링크 저장 전후 동일성, 검토 중 링크 차단을 유지한다. 일반 설정 패치 제거 후 review=True일 때만 REVIEW_ONLY를 켠다.|

|명단|기존 ID와 목표 ID 공통|행|전후 동일한 목적|전후 유지할 핵심 단언|실행 전→후 및 변경 사유|
|---|---|---|---|---|---|
|current|`test_018_expand_mysql.Test018ExpandMySQL.test_m2_disjoint_date_edit_requires_reconsideration_and_rollback`|217|기간 분리 시 검토 무효화|409·원래 날짜/결정 유지, 재선택 200, 잘못된 재결정 422|A|
|current|`test_018_expand_mysql.Test018ExpandMySQL.test_m3_trip_type_change_confirmation_and_retry`|241|기본 목적 변경 재시도|409 후보와 TRIP 유지, 승인 후 303·LIFE·중복 확정|A|
|current|`test_018_expand_mysql.Test018ExpandMySQL.test_018_crud_auto_parent_pick_and_rating`|268|자동 부모·희망·평점|부모 2, 수동 상태 거부, 희망 N→Y, WORK 1회 및 평점 결과|A|
|current|`test_018_expand_mysql.Test018ExpandMySQL.test_l1_different_trips_check_periods_concurrently_018`|328|다른 여행의 기간 검사 병행|동기화 지점 유지, 두 요청 302·302|A|
|current|`test_018_expand_mysql.Test018ExpandMySQL.test_018_regression_memo_urls_order_calendar_and_pick_score`|359|메모·링크·순서·달력·평점|부모와 메모·URL 날짜 유지, 순서 변경, PICK 평점 거부 및 숨김 제외|A|
|current|`test_018_expand_mysql.Test018ExpandMySQL.test_l1_same_destination_concurrent_life_and_work_cannot_skip_review`|418|동일 목적지 LIFE·WORK 경합|200/409와 한 행, 재시도 후 두 행과 중복 확정|A|
|current|`test_dashboard_018_http.Dashboard018HTTP.test_padded_sentinel_is_rejected_before_trip_write`|11|공백 포함 특수 날짜 차단|추가·수정 422, 연결 미호출|A|
|current|`test_dashboard_018_http.Dashboard018HTTP.test_ac04_typed_dashboard_recovery`|23|대륙 오류 복구|503 선택 유지, 부분 200 복구, 없는 대륙 안내 분리|A|
|current|`test_trip_countries.TripCountryRoutesTest.test_city_rejects_outside_explicit_or_automatic_visit`|100|도시가 부모 기간을 벗어남|명시·자동 모두 422, 국가 방문 기간 오류, 미커밋|A|
|current|`test_trip_countries.TripCountryRoutesTest.test_country_cannot_exclude_child_date`|114|국가 기간이 도시 일정을 배제|422, 도시 일정 오류, 미커밋|A|
|current|`test_trip_urls.TripURLs.test_diff_and_counts`|77|링크 차분 저장과 집계|순서·ID·무변경 버전 유지, 삭제 후 집계 동일|S|
|current|`test_trip_urls.TripURLs.test_reject_malformed_and_foreign_ids`|77|비정상 입력과 타 여행 ID 거부|422·용량 413 및 원본 행 불변|S|
|current|`test_trip_urls.TripURLs.test_multipart_urls_field_limit`|77|멀티파트 한도|500000에서 200·500001에서 413, 행·버전 불변|S|
|current|`test_trip_urls.TripURLs.test_prior_snapshot_and_stale_edits`|77|이전 버전 편집 거부|순서 변경·수정·삭제 뒤 409, 승자 데이터 유지|S|
|current|`test_trip_urls.TripURLs.test_parallel_saves`|77|병렬 저장|동일 여행 200/409 한 행, 다른 여행 200 두 건|S|
|current|`test_trip_urls.TripURLs.test_empty_lists_read_before_parallel_inserts`|77|빈 목록 동시 조회 후 추가|동기화 도달, 200 두 건 및 여행별 행·순서|S|
|current|`test_trip_urls.TripURLs.test_parallel_city_and_trip_links`|77|도시·여행 링크 독립 저장|양쪽 200, Trip·City 각각 보존|S|
|current|`test_trip_urls.TripURLs.test_rollback_after_partial_write`|77|일부 저장 후 오류|오류 주입 뒤 409, 기존 링크 복원|S|
|current|`test_trip_urls.TripURLs.test_delete_wins_against_waiting_writer`|77|삭제가 대기 중 저장보다 먼저 완료|대기 확인, 저장·상세 404, 행 불변|S|
|current|`test_trip_urls.TripURLs.test_writer_wins_against_delete`|77|저장 뒤 삭제|저장 200·삭제 302, 기존 한 행 및 후속 저장 404|S|
|current|`test_trip_urls.ExpandedURLs.test_deep_json_rejected_without_writes`|360|깊은 JSON 무쓰기|실제 깊이와 RecursionError 모의 모두 422, 행·버전 불변|A|
|current|`test_trip_urls.ExpandedURLs.test_all_types_and_review_mode`|401|네 목적의 여행 링크|두 VIEW × 네 목적, 각 저장 200, 검토·통계 동일, 링크 8행|A|
|migration|`test_018_expand_mysql.Test018ExpandMySQL.test_interrupted_prepare_and_review_lifecycle`|74|전환 중단 복구와 검토 수명|잘못된 LIFE 지정 실패·미반영, 재준비 후 ∞와 결정별 gate 변화|A|
|migration|`test_018_expand_mysql.Test018ExpandMySQL.test_review_only_and_migrated_db_guard`|184,188|구형 접근 거부 및 현행 검토|옛 1644와 현행 200·503·303, gate 거짓→참|G|
|migration|`test_018_expand_mysql.Test018ExpandMySQL.test_n2_confirmed_open_life_without_common_observed_year_is_noop`|458|공통 관측 연도 없는 LIFE|결정 303, 후보 두 건·연도·재방문 동일, 미검토 0|R|
|migration|`test_018_independent_review.ReviewCounterexamples.test_h2_review_only_offline_mode_is_not_legacy_ui`|67|검토 화면 격리|검토 200, 일반 GET·POST 503 및 연결 미호출|R|
|migration|`test_trip_urls.TripURLs.test_migration_and_missing_schema`|77|019 누락과 재설치|상세 200·링크 UI 없음·저장 503, 기존 도시 링크 보존 및 설치 후 연쇄 변경|S|
|migration|`test_trip_urls.TripURLs.test_schema_matches_016`|77|016 대비 스키마 일치|열·키·인덱스·엔진·정렬 규칙 비교|S|
|migration_extra|`test_trip_urls.ExpandedURLs.test_review_only_links`|401,421|검토 전용 링크 차단|두 VIEW × 네 목적 보존 후 저장·상세 503, 8행 유지|A+R|

**전환 기호** 각 행은 기존 목적과 핵심 단언을 그대로 보존한다. 기존 검증의 일부만 요약했으며 나머지 단언도 삭제하지 않는다.

- A — 018 강제 설정 → 기본 018. 폐기할 True 패치만 걷는다. 준비 중단 사례는 전환 중간 상태를 검사하는 격리 연결을 그대로 쓴다.
- S — 플래그 조건부 018 → 기본 018. TripURLs.setUp 77행을 공유하는 표의 12개 전체(현행 10, 전환 2)가 대상이다. expand=False로 만든 016+019에 expand_url_fixture를 항상 적용한다. LinkValidation 및 ExpandedURLs는 이 setUp을 쓰지 않는다.
- R — 과거 ENABLED=0과 검토 설정 → 기본 018과 검토 설정. 일반 요청 차단과 검토 쓰기를 보존한다. A+R은 일반 저장 후 검토로 바꾸는 순서를 유지한다.
- G — 현행 프로세스에서 017 설정과 검토 모드 교체 → 고정 프로세스의 옛 가드 및 현행 검토 전용. 모듈 혼입을 차단한다.

check_region_recovery의 동적 `patch(module + '.load_dashboard')`(test_dashboard_018_http.py 34)는 현행 호출 인자 dashboard_018을 유지한다. 과거 dashboard 로더 검증은 고정 아카이브에서 실행한다. 명단의 history 및 history_extra 12개 ID는 [원본 목록](../../../tests/regression_ids.json#L261) 그대로다. [2단계 전환](02-test-transition.md) 이후 기술 부채 A에 적힌 11개 구형 모듈은 과거 상태다. 구형 실행을 현행 제품에 유지할 근거로 쓰지 않는다.

<a id="steps"></a>
## 5. 구현 승인 이후 순서와 중간 판정

|순서|작업|통과 조건|
|---|---|---|
|4-2|**진입 전** §7의 legacyGuard 단독 스모크를 먼저 통과시킨다. 이후 승인 범위에서 신규 가드와 격리 검증을 준비한다.|기존 history 12회, migration 22회와 신규 가드 검증을 구분한다. 아카이브·서버·경로 오류는 즉시 중단한다.|
|4-3|현재 플래그를 켠 상태에서 화면·통계·읽기 분기부터 축소한다. 공통 함수는 원위치에 둔다.|test_dashboard, test_dashboard_018, test_dashboard_018_http, test_calendar, 탐색·지도·브라우저를 선별 실행한다. 전체 HTML과 부분 HTML, JSON 상태·라벨·∞·정렬·필터 복구를 기준과 비교한다.|
|4-4|국가·도시, 여행, 국가 방문, 도시 방문, 평점·삭제 순으로 쓰기 분기를 축소한다.|동일 초기 자료에서 성공·거절·충돌·오류 후 행, 링크, 부모, 검토 상태와 rollback 결과를 비교한다. E·G 필수 61개, Q3 재현과 정상 대조군을 분리 확인한다.|
|4-5|모든 소비처 정리 후 모드 함수·설정·옛 DB 가드만 제거하고 §6 보호를 유지한다. 같은 단위에서 현행 실행기·테스트 설정을 §4대로 바꾸고 현행 안내를 갱신한다.|환경값 미설정/0/1 × 검토 꺼짐/켜짐을 각각 새 프로세스로 비교한다. 템플릿 미정의 변수, 동적 import·patch 실패, 구형 SQL 잔존을 점검하고 현행 253회 및 전환·구형 검증을 재확인한다.|
|4-6|격리 결함 주입, 원상태 전체 회귀, 결과 보고 및 독립 QA 인계|아래 기준을 두 환경에서 각각 충족해야 한다.|

### 결함 주입 계획

제품·테스트 원본을 건드리지 않고 매번 새 임시 복사본과 폐기용 MySQL만 사용한다. 정상 대조 → 한 가지 변형 → 지정 검증의 실패 확인 → 깨끗한 복사본 재통과 순이다. 원문 치환이 0회 또는 복수이거나 다른 이유로 실패한 경우 검출 성공으로 세지 않는다.

|변형|검출해야 하는 관측|
|---|---|
|옛 설정 0에서만 구형 조회 선택, 검토 훅 누락 또는 허용 목록에서 검토 제거|환경 조합별 018 목적 결과 불일치, 일반 쓰기 503·DB 미호출 위반 또는 검토 200/303 실패|
|data만으로 통과, 미검토 시 일반 접속 차단, 다른 스키마 성공 캐시 재사용|partial_prepare·post_cutover_unreviewed·restart_compatibility·cache_scope에서 각각 검출한다.|
|고정 모듈 대신 현행 모듈 로드, 아카이브 SHA 불일치, 임시 구형 가드 무력화|경로·SHA 검사 또는 legacyGuard 예외 단언 실패. reviewGate 생략도 전체 실패|
|물리 무제한 덮어쓰기, VIEW 대신 저장 횟수 사용, 전체 범위의 WORK 보완 삭제|수정 전후 물리값 보존 실패, LIFE·중복 방문 수 또는 전체/선택 대표 상태의 독립 기대값 불일치|
|부모 조회 키·목적 조인 누락, 공통 overlap_year 누락, 지도 스크립트 제외|미결 도시·삭제 차단, PICK 달력, 연도 경계 및 브라우저 지도 렌더링을 각각 검증. 단순 JS 오류가 없어도 지도 표시를 확인한다.|
|대상 잠금 또는 격리 수준 변경, 필수 시나리오 축소·중복·Skip, Edge 오류 및 워커 중단|기존 잠금 관측·최종 DB 상태, 명단 비교, 비정상 종료 전파 및 자원 정리 검사로 검출한다.|

[3단계 주입 기록](03-coverage.md#qa-followup)의 제품·VIEW 독립 변형, 단언 검증, 실행기·정리 검증을 구분해 재사용한다. 소스 문장 변경에 따라 주입 지점만 재지정하고 검증 목적은 유지한다. Q1·Q2 통계 및 Q3 교착은 미해결이다. Q3의 기존 1213 재현 분기 외 임의 500을 허용하지 않는다. 새 차이가 나오면 제품 수정 없이 재현 자료와 영향을 보고한다.

### 완료 증거와 복구

- [1단계 환경](01-environment.md)의 Python 3.12.14와 3.14.5에서 각각 `python -B tests/run_regression.py --mode 018-full`, `python -B tests/check_regression_runner.py`를 실행한다. 격리 MySQL 9.7.0과 실제 Edge를 사용한다. 현행 253, 전환 기존 22와 §6 추가분, 고정 재현 12, 독립 Edge 4종, 자체 검사 5건, 3단계 필수 61개가 모두 충족되고 실패·오류·Skip·누락 0이어야 한다. ID 수가 같아도 시나리오나 단언이 줄면 중단한다.
- 로그에는 기준·후보 SHA 또는 변경 목록, 아카이브 해시, 그룹별 수집·실행 ID, 환경 조합, 각 변형의 의도·실제 실패 지점, 잠금·종료·정리 결과를 남긴다. DB 접속 정보와 개인 자료는 제외한다.
- 실패하면 해당 단위의 변경을 격리하고 임시 서버와 작업 객체 종료를 확인한다. 기준 SHA를 별도 작업 트리에 복원해 같은 격리 자료로 비교한다. 사용자 변경을 덮어쓰지 않는다. 실행 복귀 기준은 **4fab209의 ENABLED=1**이며 검토 전용이었다면 REVIEW_ONLY도 복원한다. 구형 재현 SHA는 운영 복귀본으로 사용하지 않는다. DB 변경을 포함하지 않으므로 역마이그레이션도 수행하지 않는다.
- 구현 범위는 §6의 구조·상태 검사에 한정하며 최종 승인 후 착수한다. 외부 실행 설정·직접 호출자는 저장소 밖에서 확인이 필요하다. 물리 컬럼 삭제, Q1~Q3 수정, MVC 개편, 실제 배포는 별도 범위다.

<a id="guard"></a>
## 6. R1 · 018 구조·마이그레이션 상태 호환성 가드

### 6.1 확인한 전환 순서

[전환 실행기](../../../scripts/migrate_018.py) main과 [018 운영 인계](../../018-implementation.md) 11–24행을 함께 읽어야 한다.

1. [apply_expand](../../../scripts/migrate_018_expand.py) 31–49,112–141이 컬럼·인덱스·복합 외래 키를 추가한다. 도중에 멈추면 일부만 존재할 수 있다.
2. [prepare_legacy_status와 migrate_data](../../../scripts/migrate_018_data.py) 16–81은 상태 테이블을 만들고 여행 목적·특수 종료일·옛 사전 상태를 변환한다. 같은 거래에서 `stage='data'`를 넣고 커밋한다. 재실행 시 이 행을 확인한다.
3. 그 뒤에 backfill_city_parents, create_review_tables, create_views가 실행된다. 따라서 data 행이 있어도 부모 연결·검토 테이블·VIEW가 미완성일 수 있다.
4. gate(12–69)는 차단 목록이 비면 cutover_allowed를 참으로 반환한다. 경고만 있으면 통과한다. CLI는 통과 0, 차단 2로 끝난다. gate 통과, 운영 승인 및 --ack-legacy-unlimited로 인정한 차이 목록은 이 상태 행에 저장되지 않는다. contract(71 이하)는 별도 승인 후 물리 열을 제거하는 단계이며 완료 증거로 요구하지 않는다.

**판정 한계** 자동 가드는 018의 필수 구조와 data 기록을 확인한다. 같은 구조와 기록을 가진 두 DB 중 한쪽만 부모 연결을 완료했거나 검토 승인을 받았어도 둘을 구별할 수 없다. 미검토 건이 전환 전부터 있었는지 운영 중 생겼는지도 이 정보로 확정할 수 없다. 따라서 가드 통과는 배포 승인을 뜻하지 않는다.

### 6.2 자동 가드와 배포 전 검증의 책임

|시점|책임과 근거|판정의 효력|
|---|---|---|
|배포·복원 전|기존 오프라인 절차에 따라 prepare 실행 결과, 부모 보완과 검토 완료, gate의 차단·경고, 승인된 예외, 복원본 행 비교 및 기능 검증을 확인한다. gate는 미변환 여행·특수일, 부모 불일치·목적 모호성, 무제한 차이, 미검토 중복 등을 조사한다.|근거가 부족하면 배포를 보류한다. 기존 CLI와 운영 절차만 사용하며 앱이 과거 승인 키를 저장하거나 입력받지 않는다.|
|앱에서 업무 연결을 넘기기 전|[db.get_connection](../../../db.py)에서 연결 대상, 아래 구조, 상태 행을 읽기 전용으로 검사한다. 일반·검토 전용의 DB 호환 기준은 같다.|미전환·구조 미완성·검증 불가이면 업무 SQL 전에 연결을 닫는다. 시작·최초 연결·재기동·캐시 갱신 어느 때도 앱이 gate를 호출하거나 업무 데이터를 전수 검사하지 않는다.|
|각 HTTP 요청|app.py의 review_only_018와 기존 라우트가 접근 권한·입력·검토 결정을 처리한다.|미검토 건수와 과거 승인 이력은 일반 접근 조건에 넣지 않는다. 검토 전용은 정적 파일과 검토 경로만 허용한다. 일반 요청 503이 DB 연결보다 앞선다.|

앱 import, 정적 파일 및 DB가 필요 없는 화면에는 연결을 추가하지 않는다. DB 모듈에 Flask 설정이나 검토용 우회 인자를 추가할 필요가 없다. 기존 연결 함수를 통해 DB를 사용하는 업무에만 적용한다.

|검사 순서|일반·검토 공통 필수 조건|실패 처리|
|---|---|---|
|① 연결과 대상|연결된 DATABASE()가 예정 스키마와 일치하고 서버 식별값을 읽을 수 있어야 한다. 검사 계정의 메타데이터 가시성도 확인한다.|연결 불능·인증 오류·대상 불일치·검사 권한 부족을 따로 기록하고 모두 차단한다.|
|② 상태와 열|migration_018_state의 stage 기본 키와 data 행, trip_list.trip_type, trip_country_list.visit_purpose, trip_location_list.visit_purpose와 trip_country_id, country_list.map_code, 두 사전의 pick_yn이 필요하다. COLUMNS의 타입·NULL·기본값·문자 규칙과 변환된 visit_status 의 허용 정의을 확인한다.|018 흔적이 전혀 없으면 미전환, 일부 흔적만 있거나 정의가 다르면 불완전이다. 보이지 않는 객체를 권한상 확인할 수 없으면 검증 불가로 분류한다.|
|③ 관계와 검토|INDEXES의 uq_018_map_code·uq_018_country_parent, uq_018_location_review_parent, _fk의 부모 3열 순서·참조 대상·규칙, trip_country_review·trip_location_review의 쌍 PK, 상태 열과 life/ordinary FK 네 개 및 삭제 연쇄 규칙을 비교한다.|부모나 검토 거래의 무결성을 보장하지 못하면 검토 쓰기도 차단한다.|
|④ VIEW|[018 SQL](../../../migrations/018_summary_views.sql)의 trip_country_purpose_view, trip_location_purpose_view, country_visit_purpose_union_view, location_visit_summary_view, country_visit_summary_view, country_visit_count_view, location_visit_count_view, country_region_view 전부를 실제 VIEW로 확인한다. 애플리케이션이 쓰는 ID·purpose·representative_status·횟수·희망·지역 등 각 VIEW별 산출 열을 명시한 LIMIT 0 조회로 의존성도 확인한다.|이름만 같은 테이블, 누락 열, 깨진 참조는 거부한다. 같은 열로 잘못 계산하는 VIEW는 E 집계 회귀에서 검사한다.|

필수 기본 테이블은 migration_018_state, trip_list, trip_country_list, trip_location_list, country_list, location_list, trip_country_review, trip_location_review다. 같은 이름의 VIEW로 대체할 수 없다. 상태 테이블은 stage와 completed_at 정의를 확인하고 stage='data'의 존재만 읽는다. completed_at은 데이터 변환 시각이며 최종 승인 시각으로 해석하지 않는다. visit_status는 prepare_legacy_status가 허용하는 확장형과 최종형을 모두 인정한다. 부모 키가 NULL을 허용하는 기존 정의도 유지한다. 검사에는 018 정의의 읽기 부분만 사용하며 DDL·데이터 보정·상태 기록을 수행하지 않는다. 019 trip_url 부재 시 상세 200·링크 저장 503을 구분하는 기존 동작은 유지한다.

#### 상태별 판정

아래의 일반 허용은 기존 018 라우트의 판단을 그대로 따른다는 뜻이다. 검토 전용의 일반 요청은 모든 상태에서 503이며, 표의 검토 열은 /dashboard/reviews에 한정한다.

|확인된 상태|일반 업무 연결|검토 전용의 검토 연결|처리 근거|
|---|---|---|---|
|016·017 원본, 018 흔적 없음|차단|차단|미전환|
|expand 일부만 존재하거나 필수 구조가 있어도 data 행이 없음|차단|차단|전환 상태 미충족|
|data만 존재하거나 data 이후 필수 테이블·열·인덱스·FK·VIEW 누락 또는 정의 불일치|차단|차단|구조적으로 불완전|
|data와 구조 정상, 기존 전환 검증 완료|허용|허용|정상 018|
|같은 DB에서 이후 미검토 건 발생, 재기동 포함|허용|허용|검토 대상은 기존 업무 흐름에서 처리|
|구조와 data 정상이나 과거 승인 이력 미확인 또는 업무 데이터에 gate 차단 사유 존재|구조 검사 통과|구조 검사 통과|자동 구별 불가. 최초 배포·복원 전에는 별도 검증으로 해소한다.|
|접속 장애·대상 불일치·필수 정보 확인 불가|업무 실행 불가|업무 실행 불가|접속 실패·대상 오류·검증 불가를 구조 불일치와 구분|

### 6.3 캐시와 오류 처리

- 각 연결에서 실제 서버 UUID, DATABASE(), CURRENT_USER()와 설정한 접속 대상·포트를 대조한다. 예상 스키마 불일치나 식별 실패 시 기존 성공 결과를 쓰지 않는다. 프로세스 ID·접속 대상·서버 UUID·스키마·계정·가드 정의 버전을 함께 키로 삼는다. 다른 서버의 동명 스키마와 같은 서버의 다른 스키마를 분리한다.
- 같은 키의 첫 연결에서만 잠금 안에서 성공 여부를 재확인하고 구조·상태를 검사한다. 성공만 프로세스 메모리에 보관한다. 캐시 적중 시 대상 확인 외의 반복 메타데이터 검사를 피한다. 잠금·접속·읽기에는 유한한 제한을 두며 실패는 캐시하지 않는다. 프로세스 재시작 시 다시 검사한다. 미검토 건의 생성·결정은 캐시 키나 갱신 조건에 포함하지 않는다.
- 대상 확인을 포함한 읽기 뒤 rollback으로 검사 거래를 끝내고 연결을 반환한다. 검사 실패는 rollback·close하고 업무 쓰기를 재시도하지 않는다. 검사 때문에 begin_018_write의 격리 수준 지정과 첫 잠금 시점이 바뀌지 않아야 한다. 단절·객체 누락 오류는 해당 성공 기록을 무효화한다.
- 가드 거부는 기존 pymysql 예외 처리와 구분되는 전용 예외와 503 안내로 전달한다. 미전환·구조 불완전·대상 불일치·확인 불가를 구분하고 경로별 HTML/JSON을 유지한다. 접속 실패는 기존 장애 처리와 통계 화면 복구 동작을 보존한다. DB 이름·접속 정보·원시 SQL·개인 행을 노출하지 않는다.
- 같은 서버의 같은 이름으로 복원하면 식별자가 같을 수 있다. 기존 오프라인 작업 절차에 따라 모든 워커를 중지하고 복원·DDL 후 새 프로세스에서 검사한다. 실행 중 무통지 교체, 복제된 동일 식별자, 열 모양은 같지만 계산식이 다른 VIEW는 캐시와 구조 검사만으로 완전 탐지하지 못한다. 배포 전 대상 확인·집계 회귀로 보완한다.
- scripts/migrate_018.py 119–133은 pymysql.connect로 명시한 대상에 직접 접속한다. 이 경로에 앱 가드를 넣지 않는다. prepare·gate·contract의 코드, 실행 이력, 승인 옵션과 DB 구조를 변경하지 않는다.

### 6.4 신규 검증 12개 확정 및 이전 제안 대응

기존 제안에서 9개 ID를 유지·조정하고 3개를 교체한다. 이전 명칭은 아직 구현되지 않은 후보이며 기존 287개 테스트를 삭제하거나 이름을 바꾸지 않는다. 신규 ID는 `test_018_access_guard.AccessGuardTests.test_`에 아래 접미사를 붙인다. migration_extra에 등록하고 각 행의 하위 조건은 독립 필수 명단에 고정한다.

|이전 후보|확정 접미사|격리 환경의 입력과 핵심 단언|
|---|---|---|
|unconverted|unconverted|016·017 원본에서 일반 업무와 검토 요청 차단, 업무 조회·쓰기 미실행|
|partial_prepare|partial_prepare|expand 중단, 빈 상태 테이블, 구조 정상이나 data 누락, data만 남긴 경우 및 data 커밋 직후 중단을 각각 거부|
|column_contract|column_contract|필수 기본 테이블과 7개 추가 열을 각각 누락시키고 타입·기본값·상태 정의 불일치를 검사한다. 호환되는 두 visit_status 정의는 허용|
|view_contract|view_contract|8개 VIEW별 누락·출력 열 오류·의존성 손상·동명 테이블 대체 거부|
|relation_contract|relation_contract|필수 UNIQUE의 열 순서, 부모 FK, 검토 테이블 PK 및 네 FK 참조·삭제 규칙 누락과 불일치 거부|
|invalid_data|post_cutover_unreviewed|정상 전환 기준을 먼저 확인하고 미검토 후보를 만든다. 별도 CLI 판정과 무관하게 일반 조회·무관한 정상 저장·검토 접근이 기준 018과 같고 가드가 후보를 바꾸지 않아야 한다. 데이터 오류 자체는 기존 전환 검증에서 유지|
|review_transition|review_only|미검토 상태의 일반 앱은 계속 허용한다. 검토 전용은 일반 GET·POST 503·연결 미호출, 정적 파일과 검토 GET 200, 유효한 결정 POST 303 및 검토 행만 변경. 불완전 구조는 검토 쓰기도 차단|
|legacy_ack|restart_compatibility|정상·미검토·기존 무제한 감사 차이 자료별로 같은 격리 DB에 새 앱 프로세스를 띄운다. 승인 키 공급 없이 구조 재검사 후 기동 전후 응답과 저장 결과가 동일해야 한다. 기존 CLI의 승인 차이 검증은 보존|
|ready|ready|정상 전환 DB 읽기·쓰기 허용, 유효한 NULL 부모 보존, 기존 019 누락 시 상세와 링크 응답 구분|
|failure_classes|failure_classes|접속 실패·권한 부족·검사 중 단절·구조 불일치의 원인 분리, 실패 뒤 복구 재검사|
|cache_scope|cache_scope|동시 최초 접근 검사 1회, 정상 A→불완전 B→A, 다른 서버의 동명 DB, 계정 변경과 대상 불일치에서 캐시 혼용 방지. B 복구 뒤 재검사|
|transaction_boundary|transaction_boundary|검사 직후 거래 미잔존·격리 수준 지정·잠금·롤백 확인. 별도 CLI로 미전환 복원본 prepare와 gate 실행 시 앱 가드 미호출 및 기존 결과 유지|

실접속 검증은 app.get_connection을 대체하지 않는다. [VisitMySQLTest.setUp](../../../tests/test_visit_mysql.py#L76)의 연결 패치를 그대로 사용하면 가드를 거치지 못한다. 격리 대상 제한은 유지하고 실제 연결 함수의 검사 횟수와 업무 SQL 실행 순서를 관찰한다. 차단 시 업무 행 불변과 연결 종료를 확인한다. 최초·재기동·캐시 적중에서 앱 가드가 gate를 호출하거나 검토·감사 자료를 스캔하면 실패시킨다. 정상 업무 자체의 조회와 구분해 검사한다.

**수량** 기존 253 + 22 + 12 = 287회 보존, 신규 12회 추가. 현행 253 + 마이그레이션 34 + 구형 재현 12 = **299회**다. 현행 트리 수집은 275→287개, 고정 트리는 260개다. 3단계 필수 61개와 신규 하위 조건은 구분한다. 독립 Edge 4종, 기존 자체 검사 5건과 격리 스모크는 별도다.

<a id="isolation"></a>
## 7. R2 · 구형 DB 검증은 별도 프로세스로 격리

### 근거와 선택

`git diff c41b8a09 4fab209f -- db.py config.py`에서 두 파일의 버전 차이는 없었다. 고정 db.py 1–20은 os, pymysql, `from config import *`를 사용한다. 설정은 import 때 모듈 변수로 복사되고 두 플래그는 연결 때 다시 읽힌다. 현재 [private_mysql](../../../tests/run_regression.py) 30–105는 부모 프로세스의 pymysql.connect를 제한한다. 새 Python 프로세스에 이 패치가 계승된다고 가정하면 안 된다.

|방법|평가|
|---|---|
|현행 프로세스에 별칭으로 로드|db 이름만 달라지고 sys.modules의 config·pymysql, os.environ, 전역 패치와 import 캐시를 공유한다. 예외 후 복구 누락·병행 오염 가능성이 있어 채택하지 않는다.|
|별도 인터프리터|기동·종료 및 접속 제한을 별도 관리해야 하지만 현행 앱의 전역 상태를 건드리지 않고 원본 가드를 검사할 수 있다. 채택한다.|

### 구현 전 선행 스모크와 실행 계약

1. **4-2 첫 진입 조건**은 승인 후 임시 진단으로 legacyGuard만 단독 실행해 아래의 정상·부정 대조와 종료를 확인하는 것이다. 실패하면 제품 분기 제거를 시작하지 않는다. 이번 설계 단계에서 실행하지 않았다.
2. history와 migration 모두 전체 BASE 객체 존재를 확인하고 git archive의 종료값, ZIP 무결성·커밋 주석, 필수 파일·추출 경로를 검사한다. db.py·config.py는 BASE의 원본 blob과 대조하고 history의 app.py·테스트도 기준 경로에서만 로드한다. 추출 전 절대·상위 경로와 중복 항목을 거부한다. 누락 시 HEAD 대체·자동 다운로드·Skip은 금지한다.
3. migration 워커의 격리 서버와 커밋된 prepare_review_fixture를 사용한다. 부모가 검증한 임시 서버 식별값·포트·스키마·일회성 접속 정보만 익명 파이프로 전달한다. 인자·로그·영구 파일에는 남기지 않는다. 워커에서 쓰는 동일 Python을 격리 옵션으로 실행하고 새 임시 디렉터리를 작업 위치로 쓴다. 사용자 Python 경로·dotenv·개인 DB 환경을 상속하지 않는다. 고정 config.py가 load_dotenv 호출 후 요구하는 DB_HOST·DB_USER·DB_PASSWORD·DB_NAME도 자식 내부에서 격리값으로 먼저 채운다.
4. 자식은 import 전부터 pymysql.connect를 감싼다. 지정 루프백·임시 포트·스키마만 허용하고 포트 생략 시 검증된 포트를 강제한다. 소켓·기본 설정 파일·다른 인증 대상은 접속 전에 거부한다. 서버 버전·서버 식별값·datadir·포트·DATABASE()를 부모 기대값과 대조한다. 새 sys.path에는 승인된 진단 진입점과 아카이브, 표준 라이브러리·고정 의존성만 둔다. config/db의 사전 로드 여부와 실제 __file__, 복사된 연결 변수도 검사한다. 현행 app이나 db가 섞이면 중단한다.
5. 두 플래그 0에서 옛 get_connection을 직접 실행한다. 미변환 대조본은 접속 성공 후 닫고, data 마커만 있는 준비본과 trip_type만 있는 중단본을 각각 거부해야 한다. 실제 migration의 legacyGuard에서도 원본 예외 타입·1644·거절 경로와 연결 종료를 확인한다. 다른 접속 오류로 대체 통과시키지 않는다. 부모는 정상 종료와 정확히 한 번의 구조화된 성공 신호를 모두 요구한다. 자식 종료 후 부모의 환경·모듈 객체·접속 제한이 동일함을 확인하고 현행 reviewGate를 실행한다.
6. 자식은 기존 worker_guard의 Windows 작업 객체 관리 범위에서 시작하고 개별 제한 30초 및 migration 전체 300초 중 남은 짧은 쪽을 적용한다. 초과 시 종료 요청 후 5초 내 미종료 트리를 강제 종료하고 잔존 프로세스·DB 연결을 확인한다. 정리 실패도 오류다. 서버 종료와 임시 파일 정리는 부모의 finally에서 수행한다.
7. 준비 실패(객체 없음, archive 비정상, ZIP 손상·SHA 오류, 잘못된 경로·접속 설정, 실행 불가)는 ENV_ERROR, 올바른 환경에서 가드 우회·오류 번호 불일치·DB 상태 변화는 REGRESSION_FAILURE로 구분한다. 종료 신호 누락·타임아웃은 RUNNER_ERROR로 보고한다. 모두 비정상 종료하고 COMPLETE/PASS를 내지 않는다. 부모가 첫 원인을 보존하도록 자식 결과와 종료 코드를 대조한다.

검증은 단독 스모크 → `--mode migration` → `--mode history` → `--mode 018-full` 순서다. 각 단계에서 원본 객체 부재, git 오류, 변조 ZIP, 현행 config 선로드, 다른 포트, 예외 없는 연결 성공, 신호 유실·중복, 강제 시간 초과를 독립 주입한다. 민감값 대신 원인 분류·실행군·고정 SHA·검증 결과만 남긴다. 기존 12회는 원래의 별도 history 워커에 유지한다.

<a id="dates"></a>
## 8. R3 · 검토 전용과 날짜 정책 확정

기준 ON은 [app.py](../../../app.py) 14–15가 실제로 참으로 읽는 문자열 **1**이다. 문자 ON 자체는 거짓이다. 비교 기준은 ENABLED=1에서 검토 설정만 바꾼 결과다. 요청 앞단은 review_only_018 → reject_new_special_dates → 라우트 순이다. 아래는 소스에서 확인한 분기이며 새 실행 로그가 아니다. 정상 입력은 나머지 필드·권한·DB 준비·대상 유효성 충족과 추가 충돌 없음을 전제한다.

|검토 설정·대상|입력|응답과 DB 영향|
|---|---|---|
|켜짐, 일반 GET·POST|정상·잘못된 날짜·특수 날짜 모두|먼저 503, 업무 연결·저장 없음. 유효한 정적 파일은 통과한다.|
|양쪽, /dashboard/reviews GET|정상 조회|200, 검토 조회만 수행한다.|
|양쪽, 검토 POST|유효한 검토 결정. 날짜 없음 또는 추가 일반 날짜|303, save_review 후 커밋한다. 검토 결정은 여행 날짜를 수정하지 않는다.|
|양쪽, 검토 POST|다른 값은 유효하고 부가 in_date가 2024-02-30|특수 날짜 검사 대상값이 아니며 검토 라우트는 일반 날짜를 파싱하지 않는다. 코드상 303·결정 저장 예상으로 별도 재확인한다.|
|양쪽, 허용된 POST|in_date, out_date, location_in, location_out, visit_date 중 하나라도 양끝 공백 제거 후 9999-12-31. 같은 키의 두 번째 값도 포함|422, 라우트 연결 전 거부. 검토 POST에도 적용한다.|
|양쪽, 허용된 POST|urls 배열 항목의 visit_date가 정확히 9999-12-31|422, 저장 없음. 중첩 값에는 strip이 없어 공백형을 같은 전처리 결과로 단정하지 않는다.|
|양쪽, 검토 POST|최초 대상 없음·잘못된 입력 / 잠금 대기 뒤 대상 소실|각각 422·롤백 / 409·저장 없음. 정상 결정 303과 구분한다.|
|꺼짐, 여행 추가·수정|TRIP·WORK 유효 기간, LIFE·PICK 허용된 공란|일반 성공 302, 모달 성공 303, 상세 제출 수정 성공 JSON 200. 저장 커밋.|
|꺼짐, 여행 추가·수정|공란이 아닌 잘못된 날짜|422, 저장 없음. 수정은 앞서 행 잠금을 잡을 수 있으므로 연결 미호출을 요구하지 않는다.|
|꺼짐, 여행 추가·수정|TRIP·WORK 필수일 누락 또는 역전|일반 폼 오류 재표시 200, 상세 제출 수정 오류 422, 저장 없음.|
|꺼짐, 방문·링크 수정|명시한 도시 링크 날짜가 형식 오류·범위 밖|parse_details에서 거부한다. 상세 제출 오류 422·저장 없음. 일반 폼과 다른 URL API에 일괄 적용하지 않는다.|

근거는 app.py 19–60,142–159,291–323,2058–2060,2328–2384,2642–2817 및 [visit_details.py](../../../visit_details.py) 32–76이다. 기존 LIFE 여행의 특수 종료일은 migrate_data 67–68에서 종료일·체류일 NULL로 변환한다. [safe_date](../../../purpose_018.py) 48–49와 달력의 date.max 보완은 읽기에 유지한다. 기존 도시 링크 수정 시 urls 생략은 ID·순서를 유지하고 새 기간에 포함되는 날짜만 남긴다. 개별 날짜 키 생략도 같은 보완을 적용하며 명시한 빈 값은 지운다. 저장된 옛 자료를 읽을 수 있어도 특수일 재전송은 차단한다.

**검증** 두 모드에서 같은 자료의 요청 직전·직후 여행, 방문, 검토, URL 행과 상태·Location·JSON을 비교한다. 표의 정상·거부 쌍, 반복 필드, URL 안쪽 공백, 기존 링크 기간 축소·생략을 포함한다. 검토 훅 순서 반전, 특수일 검사 누락, 검토 전용 허용 범위 확대를 임시 복사본에서 주입한다. 소스만으로 응답을 특정하지 않은 입력은 기준 SHA의 실제 응답을 먼저 기록한다.

<a id="order"></a>
## 9. R4 · 제거 순서와 회귀 차단 기준

각 행을 별도 검토 단위로 삼는다. 각 단위마다 직전 변경과 기준 SHA 대비 `git diff --stat`, `git diff --check`, `git diff -U8 4fab209f -- <대상 경로>`를 확인한다. 새 파일은 git status와 본문도 별도 확인한다. SQL 자리표시자와 인자 순서, else·elif 귀속, return·rollback·commit 깊이, 예외 종류를 기존 참 분기와 대조한다. 하나라도 설명되지 않거나 관련 테스트가 누락되면 다음 단위로 진행하지 않는다.

|순서|변경 단위|통과해야 할 검사|
|---|---|---|
|① 기준 확보|기준 앱을 활성 018로 실행해 고정 자료의 화면·JSON·SQL 결과를 기록한다. §7 스모크 및 §6 검증부터 준비한다.|정상·검토 전용 비교본과 명단 저장. 실제 가드를 거치는 경로도 따로 확인한다.|
|② 통계·읽기|app.py의 dashboard_page, calendar_page, travel_search와 목록 SQL부터 018로 고정한 뒤 dashboard.py의 옛 로더·계산기를 정리한다. context_processor는 아직 유지한다.|test_dashboard, test_dashboard_018, test_dashboard_018_http, test_calendar와 E 전체. 모듈 import, 동적 patch, 연말·윤년·반올림·하이라이트를 검증한다.|
|③ 템플릿|§2의 국가·도시 7개 → 여행 4개 → 대시보드 2개 순으로 참 분기를 고정한다. 부정 조건인 날짜 required도 점검한다.|묶음별 전체·부분 응답 비교, 필수 입력과 오류 재표시, 숨은 입력·선택값·버튼·링크·스크립트 순서를 확인한다.|
|④ 클라이언트와 문맥|실제 전달값을 확인한 후 travel.js와 불필요한 스타일만 축소한다. 템플릿·동적 참조 0 확인 후 purpose_context의 typed_018만 제거하고 PURPOSE_LABELS 공급을 유지한다.|대시보드 브라우저와 독립 Edge 4종, 검토·유지보수 화면 및 JS pageerror 0. 옛 클래스·라벨을 재삽입해 비교가 실패하는지 확인한다.|
|⑤ 쓰기|§5 4-4의 기능 순서로 app.py를 변경한다. 조건에 남는 저장 여부·입력 유무·상태 변경 비교를 각각 보존한다.|국가·도시·여행·방문·링크·평점·삭제별 정상/거절/충돌/롤백과 G 잠금·최종 행 검사. 2434는 항상 실행, 2715·2722는 POST 한정이다.|
|⑥ 진입점|새 가드를 검증한 뒤 typed_018와 옛 환경 읽기·가드만 제거한다. 현행 테스트 패치·실행기·문서 정리 후 §5 전체 회귀로 넘어간다.|미설정/0/1 × 검토 설정 조합, 잘못된 DB 차단, 구형 고정 실행 및 정적 재유입 검사.|

### 의존성 및 불완전 데이터

[dashboard_018.py](../../../dashboard_018.py) 4행을 가져오기 기준으로 재확인했다. 직접 9개는 DURATION_LABELS, YEAR_METRICS(별칭 BASE_YEAR_METRICS), days_in_year, duration, highlight, mean, percent, valid_range, date_years다. 간접 1개는 days_in_year → overlap_year → valid_range의 overlap_year다. date_years → valid_range, highlight → valid_range·duration도 유지한다. tests/test_dashboard.py의 percent 사용을 포함해 10개 심벌과 내부 import를 검사한다. 단순 모듈 로딩만으로 간접 호출 누락을 잡을 수 없어 연도별 일수와 highlight를 실제 호출한다.

- calendar_view.build_month 19–50은 trip_type 키가 없거나 None이면 typed가 거짓이며 actual_rows를 거치지 않는다. 값이 있으면 PICK 방문 제외, date.max 보완, 한쪽 날짜 복사와 역전 보완을 한다. 여행 자체 PICK 제외·LIFE의 관측 기간 처리는 별도다. 같은 행의 키 누락·NULL·유효값에 대해 날짜별 ID와 incomplete를 기준과 비교한다.
- app.group_trip_cities 1685–1698은 부모 키가 있으면 ID 일치로 좁힌다. 명시 NULL은 정상 부모 ID와 일치하지 않아 미결이다. 키가 없으면 같은 국가 후보 하나를 그대로 사용하고 복수일 때만 기간 포함으로 좁힌다. 후보 0·1·2, 날짜 누락과 경계일별로 cities·pending·timeline_order와 country_delete_block을 대조한다. 두 보완 경로를 강제로 통합하는 변형은 실패해야 한다.

### 화면과 재유입 검사

[대시보드 브라우저](../../../tests/test_dashboard_browser.py) DashboardBrowserTests.test_desktop_and_mobile_filters와 [독립 Edge](../../../tests/edge_suite.py)의 city-period(1280), detail-close(1440·390·320), calendar-filters 및 travel-filters(각 1280·375·320)를 실행한다. 동일 자료로 국가·도시 목록/상세/폼, 여행 상세·메모·목적·링크, 달력, 통계 전체와 X-Dashboard-Results 부분 응답, 검토 전용 503을 비교한다. 동적 포트 등 재현 불가능한 값만 사전 명시해 제외한다. 사용자 문구·DOM 순서·상태 코드·Location·지도 렌더링·JSON·버전 충돌 동작은 비교에서 제외하지 않는다. VisitMySQLTest.setUp 76의 연결 교체를 이용하는 Edge 자료만으로 가드 검증을 대신하지 않는다.

현행 제품 경로를 대상으로 추적 파일과 새 파일을 함께 검색한다. 문자열 검색에 Python 구문 트리의 import 별칭·getattr·getenv·config 키 접근, Jinja 변수·조건·include, JS 동적 상태 키를 더한다. TRAVEL_018_ENABLED, typed_018, 옛 dashboard 로더·빌더, parse_unlimited_visit, 옛 쓰기 SQL이 다시 나타나면 실패시킨다. 과거 이력·고정 실행·부정 진단은 파일 전체 면제 없이 허용 위치와 목적을 지정한다. REVIEW_ONLY와 현행 master_status 보완을 금지 목록에 넣지 않는다. 문자열 조합은 정적 탐색으로 완전 검출할 수 없어서 환경값 변경 시 동일 응답·실제 조회 경로도 확인한다.

<a id="defects"></a>
## 10. R5 · 알려진 제품 결함과 필수 명단

|구분과 근거|현재 재현 단언|정상 정책 및 보존 경계|
|---|---|---|
|Q1 · test_dashboard.DashboardTests.test_ambiguous_cross_year_and_first_visit 346–352|날짜 미상 연말 여행 이후 3월 재방문만 보이는 2024 요약에서 known_defect=Q1은 unresolved_first 국가 1·도시 1|선택 범위 정상 목표는 0·0. 별도 여행 2 선택 시 기존 0·0 유지|
|Q2 · test_dashboard.DashboardTests.test_domestic_only_vs_mixed_and_unknown 427–433|국내 제외·국가 2 선택에서 여행 1건인데 제외된 미등록 여행 안내도 1건인 known_defect=Q2|안내 정상 목표 0. 여행 2까지 지정한 대조군은 여행 1·안내 0 유지|
|Q3 · test_visit_mysql.VisitMySQLTest.test_city_name_by_country, coverage_races.py 85–133|별도 known_defect 인자 대신 insert_empty의 조건부 재현 분기다. 빈 두 국가에서만 피해 요청 오류 목록 [1213]·HTTP 500·commit 없음·피해 최대 1건을 함께 요구한다.|교착 없으면 양쪽 302. different_countries의 직렬 INSERT와 insert_populated의 동시 INSERT는 두 성공이 필수다. 성공마다 /locations 이동·1회 커밋은 concurrent_inserts에서 확인한다. 새 행은 성공 국가만, 기존 행은 그대로다.|

세 결함 모두 미해결로 유지한다. G-04는 국가 행 잠금과 도시명 중복 검사 후 실제 INSERT 직전 두 연결의 RECORD 잠금을 관측하는 coverage_locks.Pair.run에 의존한다. 1213 재현 여부를 회귀 합격과 별도 기록한다. 임의의 500이나 기존 도시가 있는 조건의 교착은 실패다. 향후 Q3 수정 승인 시 관측 지점과 허용 분기를 함께 바꾼다.

[coverage_contract.py](../../../tests/coverage_contract.py) 41–50은 NEW·EXISTING·BASELINE의 키와 값뿐 아니라 명단 길이도 고정한다. 기존 3단계 55+6=61개와 이전 8개 메서드 보호를 유지한다. R1 신규 12개에 대해 신규 독립 기대 목록을 합치고 migration_extra에 추가된 12개 ID의 정확한 소속도 대조한다. 12개 모두 하위 명단에 등록하므로 길이 벡터는 [234,21,5,4,7,19,1,28]에서 [234,21,5,4,7,19,13,40]으로 바뀐다. 원본 260 집계는 유지한다. 신규 목록에서 기존 61개를 덮어쓰지 않는다.

등록 키 누락·빈 배열·부분 삭제·중복·군 이동·실제 실행 누락·실패·Skip을 각각 주입한다. RequiredResult.addSubTest와 verify에서 실제 실행까지 대조하고 자식·전체 실행 종료가 모두 실패해야 한다. 기존 자체 검사 5건의 목적과 URL 자동 생성 16개 검증도 유지한다. 자세한 29개 ID의 전후 목적·실행·단언은 §4 표에 있다.

<a id="review"></a>
## 11. 독립 리뷰 반영 대장

|판정·위치|확인 근거와 보완|승인 후 검증|잔여 위험|
|---|---|---|---|
|R1 범위 조정 · §1,3,6,10|data 기록과 필수 객체를 함께 확인한다. 운영 접근에 gate 판정과 사용자 승인 이력을 사용하지 않는다.|신규 12개로 미전환·중단 차단, 미검토·재기동 호환, 검토 전용·CLI 독립 및 캐시 분리 확인|동일 구조의 전환 이력 차이, 동일 식별자 복원, VIEW 계산 의미는 배포 전 별도 확인|
|R2 수용 · §4,7|구형 config import와 프로세스별 pymysql 패치를 확인해 별도 프로세스를 선택했다.|단독 스모크, migration·history·전체 및 실패 주입|고정 객체 보유와 Windows 자식 정리에 의존|
|R3 수용 · §1,8|요청 훅과 라우트 순서를 대조해 활성 018 기준으로 확정했다.|정상·특수·잘못된 날짜와 기존 링크 수정 비교|부가 입력의 실제 응답은 기준 실행에서 확인 필요|
|R4 수용 · §2,5,9|공통 10개와 누락·NULL의 차이를 확인하고 화면부터 단계별 검증한다.|diff, 브라우저·Edge, 재유입 변형|외부 호출자와 런타임 문자열 조합은 정적 분석 한계|
|R5 수용 · §4,10|29개 ID, 공통 준비 12개, 결함 3건, 필수 61개와 명단 고정값을 분리했다.|원본·추가 ID 대조와 고의 누락 검출|G-04 잠금 구현 의존과 자동 생성 조합의 명단 밖 위험|

**최종 판정** 소유자가 잼민이의 재검토 결과를 수용해 R1~R5와 R1 범위 조정을 최종 승인하고 독립 설계 리뷰를 종료했다. 리뷰어는 설계서를 검토했으며 실제 소스·DB·실행 환경을 직접 검증한 증거는 없다. 구현 및 실행 검증에서 legacyGuard 단독 선행 스모크, 동일 구조 DB의 이력·복원 식별 한계, REVIEW_ONLY 부가 입력 응답, G-04 잠금 관측 및 기존 검증 목적 보존을 확인한다.
