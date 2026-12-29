# 020 2-1 자동화 테스트 전환 설계

기준 브랜치 `refactor/020-01-environment` · 1단계 완료 SHA `c41b8a09d2574fc1622bb286c2f3e5fe1cc7e499`

**승인 전 설계안**. 제품 회귀는 처음부터 끝까지 018 활성 상태로 실행한다. 옛 DB에서 출발하는 전환 검사와 구 화면의 과거 계약은 독립 실행한다. 기존 기능·검증을 없애거나 제품·DB 구조를 바꿀 필요는 없다. 아래 진단은 기준 코드의 관찰값이며 전환 후 통과 예측이 아니다.

[기준과 진단](#baseline) · [분류](#categories) · [집계](#totals) · [260건 상세](#cases) · [전환 근거](#rules) · [실행 체계](#runner) · [위험과 완료 기준](#gates) · [리뷰 수용표](#review) · [구형 보존·집계](#history) · [기대값 27건](#expected) · [단언·하위 ID](#assertions) · [실행 판정·브라우저](#browser)

참조 문서 — [020 목차](../00-index.md) · [1단계 환경 및 결과](01-environment.md) · [실행 가이드](../06-testing.md) · [정책](../14-policy.md) · [테스트 현황](../15-tests.md) · [기술 부채](../16-debt.md)

<a id="baseline"></a>

## 1. 기준과 진단

[현재 실행기](../../../tests/run_regression.py#L18)의 default는 017로 시작한다. 018-split은 018로 시작하지만 SplitResult.startTest가 LEGACY 11개 모듈을 테스트별로 False로 덮어쓴다. rating_browser의 trip_urls_in_edge는 예외이고, 개별 테스트 안에서도 모드를 바꾼다. 따라서 184는 모듈 소속 수다. 184개 모두가 017 경로만 실행됐다는 뜻으로 읽으면 안 된다.

|비교 대상|메서드|통과|실패|오류|Skip|
|---|---:|---:|---:|---:|---:|
|1단계 기록, Python 3.12.14·3.14.5 각각 default 및 018-split 각 회차|260|259|1|0|0|
|이번 진단, 3.12.14에서 모듈별 강제 전환만 해제|260|153|51|56|0|

이번에는 1단계 격리 환경에서 [private_mysql](../../../tests/run_regression.py#L37)로 임시 MySQL 9.7.0을 띄우고 외부 설정 파일 로딩을 막았다. 아래 실행 조건을 모두 켜고 앱을 읽기 전에 TRAVEL_018_ENABLED=1, TRAVEL_018_REVIEW_ONLY=0을 지정했다. tests 디렉터리를 unittest로 자동 수집하고 SplitResult 대신 결과 기록만 하는 임시 수집기로 실행했다. 저장소 실행기는 수정하지 않았다. 별도 Edge 4개는 1단계 통과 기록만 참조하며 이번 260건에 포함하지 않았다.

하위 검사(subTest)까지 집계한 원시 실패 186건·오류 98건은 중복이 있다. 표는 소속 메서드별로 오류 > 실패 > 건너뜀 > 통과 순으로 한 번만 센다. 실패는 예상과 다른 결과, 오류는 예외로 검사를 마치지 못한 경우다. 미통과 107건은 모두 11개 모듈에서 발생했다. 예컨대 구 준비 DB의 열·VIEW 누락(1054·1146), 모의 응답 부족, SQLite 구문 차이가 섞여 있으므로 제품 결함 107건으로 판단할 수 없다.

반대로 구 dashboard 함수를 직접 호출하거나 내부에서 False를 설정하면 진단이 통과해도 현행 경로를 검증하지 않는다. 나머지 76건도 이 관점에서 검토했다. 분류는 각 메서드의 입력·검사문 및 호출 경로를 근거로 한 **제안**이다. 첫 오류 뒤의 모든 검사와 변경 후 정확한 수치는 구현 시 재검증한다.

<a id="categories"></a>

## 2. 표 읽는 법

- U 유지 — 기존 입력·판정문을 그대로 사용한다. 공통 실행기의 환경 지정이나 실행군 배치는 바뀔 수 있다.
- F 준비 변경 — 합성 데이터, 모의 DB 응답, 호출 대상, 실행 조건 또는 질의 식별 방법을 조정한다. 검증하는 업무 결과는 유지한다.
- P 기대 변경 — 018 정책이나 저장·조회 계약에 맞춰 단언의 근거를 조정한다. F도 필요하면 P로 센다. 27건 중 26건이 이 범주이고 나머지 1건은 별도 표시 문구 보정이다.
- L 별도 보존 — 구 방식 자체가 검증 목적이다. 현행 경로에 구 기능을 다시 허용하지 않는다.
- R 중복·폐기 검토 — 입력, 실행 경로, 실패 조건, 최종 상태가 모두 같다고 입증된 건이 없어 0건이다. 예를 들어 visit_mysql의 병행 추가·수정과 018_expand_mysql의 기간 검사 병행은 관찰 지점이 다르다. 삭제 제안은 없다.
- 주 실행군은 원본 ID의 책임을 한 번만 센다. 혼합 테스트의 분리할 하위 검사는 5절에 명시한다. 현행은 018 제품·공통 기능, 이관은 DB 전환·복구·검토 진입 통제, 구형은 017 전용이다.

|조건|기준 코드에서 필요한 환경|
|---|---|
|T|1단계 Python 의존성. 순수 계산, Flask 테스트 클라이언트, 모의 객체 또는 파일 검사. 별도 DB 서버 불필요|
|S|T와 메모리 SQLite 대체 연결. 전환 뒤 DB 사용 사례는 M|
|M|TRAVEL_TEST_MYSQL=1, 격리 서버와 테스트별 초기 스키마. 018_expand_mysql은 전환 전 자료, visit_mysql은 009부터 016 및 019까지의 준비, trip_urls는 모드별 확장 사용|
|W|Windows 및 TRAVEL_TEST_MYSQL_BIN의 서버·클라이언트. 네트워크를 끈 전용 파이프 연결|
|N|Node와 잠금 파일 기준 패키지, ECharts 오프라인 렌더링|
|B|TRAVEL_TEST_DASHBOARD_BROWSER=1, Python Playwright와 TRAVEL_TEST_CHROMIUM_BIN으로 지정한 브라우저, 모의 DB·로컬 서버|
|E|M 및 TRAVEL_TEST_EDGE=1, Node Playwright와 실제 Edge, 임시 서버|

<a id="totals"></a>

## 3. 모듈별 집계

|소속|모듈|건수|U|F|P|L|R|현행|이관|구형|통과|실패|오류|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|기타|test_018_expand_mysql|14|14|0|0|0|0|6|8|0|14|0|0|
|기타|test_018_independent_review|9|9|0|0|0|0|8|1|0|9|0|0|
|기타|test_calendar|11|5|6|0|0|0|11|0|0|11|0|0|
|11개|test_countries|24|10|9|3|2|0|22|0|2|11|11|2|
|11개|test_dashboard|27|2|17|8|0|0|27|0|0|25|2|0|
|기타|test_dashboard_018|8|8|0|0|0|0|8|0|0|8|0|0|
|기타|test_dashboard_018_http|3|2|0|0|1|0|2|0|1|3|0|0|
|11개|test_dashboard_browser|1|0|1|0|0|0|1|0|0|0|1|0|
|11개|test_locations|17|4|10|2|1|0|16|0|1|5|9|3|
|기타|test_purpose_018|7|7|0|0|0|0|7|0|0|7|0|0|
|11개|test_rating_browser|6|1|5|0|0|0|6|0|0|1|0|5|
|11개|test_region_validation|4|0|4|0|0|0|4|0|0|0|4|0|
|11개|test_travel|10|10|0|0|0|0|10|0|0|10|0|0|
|11개|test_trip_countries|23|9|8|6|0|0|23|0|0|12|1|10|
|기타|test_trip_urls|16|14|2|0|0|0|14|2|0|16|0|0|
|11개|test_trips|14|9|2|3|0|0|14|0|0|9|5|0|
|기타|test_visit_count_views|4|4|0|0|0|0|0|4|0|4|0|0|
|11개|test_visit_delete|12|1|10|1|0|0|12|0|0|1|0|11|
|11개|test_visit_mysql|46|3|38|4|1|0|39|6|1|3|18|25|
|기타|test_world_map|4|4|0|0|0|0|4|0|0|4|0|0|
|**11개**|**합계**|184|49|104|27|4|0|174|6|4|77|51|56|
|**기타**|**합계**|76|67|8|0|1|0|60|15|1|76|0|0|
|**전체**|**합계**|260|116|112|27|5|0|234|21|5|153|51|56|

<a id="cases"></a>

## 4. 모듈별 변경과 테스트별 전환표

### test_018_expand_mysql · 14건

Test018ExpandMySQL의 전환 전 시작점을 보존한다. CRUD·경합은 준비 완료 뒤 활성 경로로 실행하고 중단·복구 및 검토 차단은 새 DB마다 수행한다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_018_expand_mysql.Test018ExpandMySQL.test_interrupted_prepare_and_review_lifecycle](../../../tests/test_018_expand_mysql.py#L43)|M|통과|U|이관|준비 중단 후 재개와 검토 상태 전이|
|2|[test_018_expand_mysql.Test018ExpandMySQL.test_nullable_link_immutable_trip_country_and_rerun](../../../tests/test_018_expand_mysql.py#L94)|M|통과|U|이관|부모 NULL 허용·기존 회차 키 불변·재실행|
|3|[test_018_expand_mysql.Test018ExpandMySQL.test_review_fk_cascade_and_same_destination](../../../tests/test_018_expand_mysql.py#L114)|M|통과|U|이관|검토 외래 키 연쇄 삭제와 동일 목적지 제한|
|4|[test_018_expand_mysql.Test018ExpandMySQL.test_data_backfill_views_and_life_reversion](../../../tests/test_018_expand_mysql.py#L127)|M|통과|U|이관|기존 자료 보충과 VIEW·LIFE 해제 후 복원|
|5|[test_018_expand_mysql.Test018ExpandMySQL.test_review_only_and_migrated_db_guard](../../../tests/test_018_expand_mysql.py#L177)|M|통과|U|이관|검토 전용 모드와 전환된 DB의 잘못된 실행 차단|
|6|[test_018_expand_mysql.Test018ExpandMySQL.test_legacy_unlimited_loss_is_explicit_block_or_ack](../../../tests/test_018_expand_mysql.py#L196)|M|통과|U|이관|기존 무제한 정보 손실 차단·명시적 승인|
|7|[test_018_expand_mysql.Test018ExpandMySQL.test_m2_disjoint_date_edit_requires_reconsideration_and_rollback](../../../tests/test_018_expand_mysql.py#L210)|M|통과|U|현행|기간 분리 시 재검토와 실패 취소|
|8|[test_018_expand_mysql.Test018ExpandMySQL.test_m3_trip_type_change_confirmation_and_retry](../../../tests/test_018_expand_mysql.py#L235)|M|통과|U|현행|여행 유형 변경 확인과 재시도|
|9|[test_018_expand_mysql.Test018ExpandMySQL.test_018_crud_auto_parent_pick_and_rating](../../../tests/test_018_expand_mysql.py#L260)|M|통과|U|현행|018 등록·수정·삭제와 부모 자동 선택·PICK·평점|
|10|[test_018_expand_mysql.Test018ExpandMySQL.test_l1_different_trips_check_periods_concurrently_018](../../../tests/test_018_expand_mysql.py#L296)|M|통과|U|현행|다른 여행의 기간 검사 병행|
|11|[test_018_expand_mysql.Test018ExpandMySQL.test_018_regression_memo_urls_order_calendar_and_pick_score](../../../tests/test_018_expand_mysql.py#L341)|M|통과|U|현행|메모·링크·순서·달력·PICK 점수 회귀|
|12|[test_018_expand_mysql.Test018ExpandMySQL.test_h1_gate_blocks_open_and_undated_life_on_real_mysql](../../../tests/test_018_expand_mysql.py#L391)|M|통과|U|이관|열린 기간·날짜 미상 LIFE의 전환 차단|
|13|[test_018_expand_mysql.Test018ExpandMySQL.test_l1_same_destination_concurrent_life_and_work_cannot_skip_review](../../../tests/test_018_expand_mysql.py#L401)|M|통과|U|현행|같은 목적지 LIFE·WORK 동시 저장 시 검토 누락 방지|
|14|[test_018_expand_mysql.Test018ExpandMySQL.test_n2_confirmed_open_life_without_common_observed_year_is_noop](../../../tests/test_018_expand_mysql.py#L439)|M|통과|U|이관|확정된 열린 LIFE의 공통 관측 연도 부재 시 무변경|

### test_018_independent_review · 9건

ReviewCounterexamples의 수작업 반례는 계산 코드와 분리한 채 유지한다. 검토 전용 부팅 검사만 별도 프로세스로 옮긴다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_018_independent_review.ReviewCounterexamples.test_c1_nonoverlap_keeps_life_history_and_first_year](../../../tests/test_018_independent_review.py#L14)|T|통과|U|현행|비중첩 LIFE 이력·최초 연도 유지|
|2|[test_018_independent_review.ReviewCounterexamples.test_c1_one_confirmed_pair_does_not_suppress_other_year](../../../tests/test_018_independent_review.py#L29)|T|통과|U|현행|한 쌍 확정이 다른 연도 방문까지 지우지 않음|
|3|[test_018_independent_review.ReviewCounterexamples.test_h1_open_and_unknown_life_are_candidates_not_observed_years](../../../tests/test_018_independent_review.py#L39)|T|통과|U|현행|열린 기간·미상 LIFE는 후보이며 관측 연도 아님|
|4|[test_018_independent_review.ReviewCounterexamples.test_open_life_confirmed_same_year_only_and_disjoint_same_year](../../../tests/test_018_independent_review.py#L51)|T|통과|U|현행|열린 LIFE의 같은 연도 확정 범위와 같은 해 비중첩 구분|
|5|[test_018_independent_review.ReviewCounterexamples.test_h2_review_only_offline_mode_is_not_legacy_ui](../../../tests/test_018_independent_review.py#L66)|T|통과|U|이관|검토 전용 오프라인 모드에서 구 화면 차단|
|6|[test_018_independent_review.ReviewCounterexamples.test_r1_filtered_duplicate_representative_preserves_visible_visit](../../../tests/test_018_independent_review.py#L77)|T|통과|U|현행|필터가 중복 대표 행을 가려도 보이는 방문 유지|
|7|[test_018_independent_review.ReviewCounterexamples.test_r2_country_city_year_evidence_is_identical_in_full_and_annual_scope](../../../tests/test_018_independent_review.py#L106)|T|통과|U|현행|전체·연간 범위에서 국가·도시 연도 근거 일치|
|8|[test_018_independent_review.ReviewCounterexamples.test_n1_one_life_country_with_multiyear_city_is_one_visit](../../../tests/test_018_independent_review.py#L144)|T|통과|U|현행|다년 도시가 있는 단일 LIFE 국가 방문은 한 번|
|9|[test_018_independent_review.ReviewCounterexamples.test_n1_country_life_cities_and_mixed_purposes_dedup_by_trip](../../../tests/test_018_independent_review.py#L161)|T|통과|U|현행|도시와 목적 혼합 시 국가를 여행 단위로 중복 제거|

### test_calendar · 11건

trip()과 build_month 입력에 유형을 채워 누락 시 구 분기 통과를 막는다. 첫 사례의 공개 N과 이름 불변도 유지한다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_calendar.CalendarTests.test_life_record_is_excluded_from_calendar_only](../../../tests/test_calendar.py#L13)|T|통과|F|현행|달력에서만 LIFE 제외. 명시 LIFE와 공개 일반 여행 대조|
|2|[test_calendar.CalendarTests.test_visibility_ignores_names_and_visit_limits](../../../tests/test_calendar.py#L24)|T|통과|F|현행|이름·무제한과 무관한 노출. 유형과 공개 값 명시|
|3|[test_calendar.CalendarTests.test_new_year_and_multiple_years](../../../tests/test_calendar.py#L39)|T|통과|F|현행|연말·다년 일정의 날짜 배치. 공개 TRIP 지정|
|4|[test_calendar.CalendarTests.test_leap_day_and_missing_dates](../../../tests/test_calendar.py#L47)|T|통과|F|현행|윤일·날짜 누락 처리. 유형과 공개 값 지정|
|5|[test_calendar.CalendarTests.test_place_dates_are_not_inferred](../../../tests/test_calendar.py#L54)|T|통과|F|현행|장소 날짜 추론 금지. 명시 목적·실제 날짜 준비|
|6|[test_calendar.CalendarTests.test_calendar_filters_on_real_dates](../../../tests/test_calendar.py#L63)|T|통과|F|현행|실제 날짜 기준 필터. 유형·공개·목적 자료 준비|
|7|[test_calendar.CalendarTests.test_panel_state_is_independent_of_calendar_filters](../../../tests/test_calendar.py#L78)|T|통과|U|현행|달력 필터와 상세 패널 상태 독립|
|8|[test_calendar.CalendarTests.test_calendar_vary_full_and_partial](../../../tests/test_calendar.py#L92)|T|통과|U|현행|전체·부분 응답 Vary 구분|
|9|[test_calendar.CalendarTests.test_calendar_vary_merges_existing_values](../../../tests/test_calendar.py#L102)|T|통과|U|현행|기존 Vary 값과 병합|
|10|[test_calendar.CalendarTests.test_route_and_validation](../../../tests/test_calendar.py#L109)|T|통과|U|현행|달력 경로와 입력 유효성|
|11|[test_calendar.CalendarTests.test_database_error_is_not_empty_calendar](../../../tests/test_calendar.py#L122)|T|통과|U|현행|조회 장애가 빈 달력으로 보이지 않음|

### test_countries · 24건

국가 사전의 읽기 결과와 제출 폼을 구분한다. master_018_values 거부 전에 막히지 않도록 중복·잠금 검사에 유효 입력을 준다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_countries.CountryModalTest.test_list_opens_country_detail_and_keeps_search_and_sort](../../../tests/test_countries.py#L40)|T|통과|U|현행|목록에서 상세 열기·한영 검색·실시간 횟수 정렬 유지|
|2|[test_countries.CountryModalTest.test_detail_and_edit_fragments_link_back_to_each_other](../../../tests/test_countries.py#L58)|T|통과|F|현행|상세↔편집 조각 왕복. 읽기 행에 pick_yn·map_code 제공|
|3|[test_countries.CountryModalTest.test_detail_lists_only_cities_belonging_to_country](../../../tests/test_countries.py#L82)|T|실패|F|현행|국가별 소속 도시만 노출. WANT 자료를 PICK으로 바꿔 방문 희망과 LIMIT 유지|
|4|[test_countries.CountryModalTest.test_detail_searches_both_names_and_keeps_search_in_page_links](../../../tests/test_countries.py#L109)|T|통과|U|현행|한영 이름 검색과 다음 페이지의 검색어 보존|
|5|[test_countries.CountryModalTest.test_detail_keeps_search_when_no_cities_match](../../../tests/test_countries.py#L130)|T|통과|U|현행|검색 0건 안내와 페이지 링크 숨김|
|6|[test_countries.CountryModalTest.test_trips_tab_loads_active_trips_linked_to_country_and_keeps_city_state](../../../tests/test_countries.py#L140)|T|통과|U|현행|활성 연결 여행 탭과 도시 검색·페이지 복귀|
|7|[test_countries.CountryModalTest.test_trips_tab_shows_empty_state](../../../tests/test_countries.py#L161)|T|통과|U|현행|연결 여행 없는 탭 안내|
|8|[test_countries.CountryModalTest.test_country_opened_from_city_shows_basic_information_and_back](../../../tests/test_countries.py#L168)|T|통과|U|현행|도시에서 국가 열 때 기본 정보와 뒤로 가기|
|9|[test_countries.CountryModalTest.test_modal_save_commits_and_redirects_to_updated_detail](../../../tests/test_countries.py#L184)|T|오류|P|현행|모달 수정 확정·303 유지. STAY 직접 저장 대신 pick_yn·map_code 저장과 WORK 조회 분리|
|10|[test_countries.CountryModalTest.test_unlimited_country_edit_preserves_null](../../../tests/test_countries.py#L200)|T|실패|L|구형|수동 무제한 체크와 물리 횟수 NULL 보존은 구 폼 전용. 현행 LIFE 결과와 구분|
|11|[test_countries.CountryModalTest.test_invalid_unlimited_flag_does_not_write](../../../tests/test_countries.py#L216)|T|실패|P|현행|비정상 무제한 입력에 쓰기 금지. 018은 값과 무관하게 수동 필드 자체를 거부|
|12|[test_countries.CountryModalTest.test_invalid_visit_status_rejected_on_add_and_edit](../../../tests/test_countries.py#L226)|T|실패|P|현행|잘못된 상태의 추가·수정 차단. 상태 선택 오류 대신 수동 입력 거부 사유와 무변경|
|13|[test_countries.CountryModalTest.test_valid_visit_status_saved_on_add_and_edit](../../../tests/test_countries.py#L247)|T|실패|L|구형|옛 유효 상태 직접 저장과 바인딩은 018에서 금지. 구 계약으로 보존|
|14|[test_countries.CountryModalTest.test_duplicate_keeps_modal_form_and_submitted_values](../../../tests/test_countries.py#L263)|T|실패|F|현행|중복 오류 시 수정 모달 값 유지. 상태 입력 제거 후 이름 검사까지 도달|
|15|[test_countries.CountryModalTest.test_duplicate_detected_by_database_rolls_back_modal_save](../../../tests/test_countries.py#L278)|T|실패|F|현행|1062 시 취소·모달 유지. 새 SQL 호출 순서에 오류 주입|
|16|[test_countries.CountryModalTest.test_direct_edit_still_returns_to_list_after_save](../../../tests/test_countries.py#L295)|T|실패|F|현행|일반 수정 후 목록 복귀. 구 상태 필드 제거|
|17|[test_countries.CountryModalTest.test_missing_country_returns_not_found](../../../tests/test_countries.py#L307)|T|통과|U|현행|대상 국가 누락 404|
|18|[test_countries.CountryModalTest.test_add_modal_loads_form_and_duplicate_keeps_entered_values](../../../tests/test_countries.py#L313)|T|실패|F|현행|추가 모달 초기값 및 중복 입력 유지. 허용된 폼 사용|
|19|[test_countries.CountryModalTest.test_modal_add_redirects_to_new_country_detail](../../../tests/test_countries.py#L335)|T|오류|F|현행|신규 ID로 303 상세 이동. pick_yn·지도 필드 사용|
|20|[test_countries.CountryModalTest.test_direct_add_still_returns_to_list_after_save](../../../tests/test_countries.py#L349)|T|실패|F|현행|일반 추가 후 목록 복귀. 구 상태 제거|
|21|[test_countries.CountryModalTest.test_country_add_wait_timeout_keeps_form_without_inserting](../../../tests/test_countries.py#L361)|T|실패|F|현행|한글명 잠금 대기 실패 시 입력 유지·미삽입. 유효 폼부터 준비|
|22|[test_countries.CountryModalTest.test_check_name_uses_each_language_and_ignores_whitespace](../../../tests/test_countries.py#L370)|T|통과|U|현행|언어별 중복 확인과 공백 제거|
|23|[test_countries.CountryModalTest.test_empty_name_check_skips_database](../../../tests/test_countries.py#L385)|T|통과|U|현행|빈 이름은 DB 호출 생략|
|24|[test_countries.CountryModalTest.test_edit_name_check_excludes_current_country](../../../tests/test_countries.py#L392)|T|통과|U|현행|수정 중 자기 국가를 중복에서 제외|

### test_dashboard · 27건

직접 가져온 build_dashboard·load_dashboard를 dashboard_018로 전환한다. 두 검토 목록과 목적 자료를 채우고 원래 반례별 예상 수치를 손으로 검산한다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_dashboard.DashboardTests.test_open_ended_visits_preserve_normal_trip_metrics](../../../tests/test_dashboard.py#L61)|T|통과|P|현행|무기한 추가 전후 일반 여행 지표 불변. LIFE·관측 연도와 연간 필드로 재산정|
|2|[test_dashboard.DashboardTests.test_multiple_open_ended_records_and_missing_dates](../../../tests/test_dashboard.py#L82)|T|통과|P|현행|복수 무기한·미상 날짜. LIFE 관측 연도와 국가별 여행·도시별 날짜 사건 구분|
|3|[test_dashboard.DashboardTests.test_unknown_open_visit_can_precede_known_arrival](../../../tests/test_dashboard.py#L109)|T|통과|F|현행|날짜 미상 LIFE가 최초 방문보다 앞설 가능성. 명시 유형과 관측 경계 제공|
|4|[test_dashboard.DashboardTests.test_open_end_only_is_not_an_exact_arrival](../../../tests/test_dashboard.py#L124)|T|통과|F|현행|종료일만으로 정확한 최초 도착을 단정하지 않음. LIFE 시작 범위 제공|
|5|[test_dashboard.DashboardTests.test_overlap_affects_revisits_only](../../../tests/test_dashboard.py#L136)|T|통과|P|현행|겹친 방문의 재방문만 조정. 자동 차감 대신 확정 쌍·공통 연도에서만 병합하고 평가·원행 유지|
|6|[test_dashboard.DashboardTests.test_sentinel_visit_dates_never_expand_years](../../../tests/test_dashboard.py#L156)|T|통과|F|현행|방문 특수 날짜의 연도 확장 금지와 원본 보존. 여행 자체는 명시 유형 사용|
|7|[test_dashboard.DashboardTests.test_error_keeps_requested_year](../../../tests/test_dashboard.py#L167)|T|통과|U|현행|조회 장애에도 요청 연도 유지와 503|
|8|[test_dashboard.DashboardTests.test_counts_ratings_and_status_independent](../../../tests/test_dashboard.py#L174)|T|통과|P|현행|횟수·평가·상태 독립성. 3상태 위치값을 4목적 코드로, 재방문 분모를 유효 사건 기준으로|
|9|[test_dashboard.DashboardTests.test_year_boundary_and_first_ever](../../../tests/test_dashboard.py#L192)|T|통과|P|현행|연말 경계와 생애 최초 방문. 국가·도시 증거 합집합 및 연도별 상태 기준으로 검산|
|10|[test_dashboard.DashboardTests.test_domestic_and_wishlist](../../../tests/test_dashboard.py#L203)|T|통과|P|현행|국내 제외와 희망지. WANT를 PICK으로 바꾸고 실제 여행 제외 확인|
|11|[test_dashboard.DashboardTests.test_selected_city_and_trips_and_region](../../../tests/test_dashboard.py#L217)|T|통과|F|현행|도시·여행·대륙 교집합과 평점. 018 목적·희망 데이터 준비|
|12|[test_dashboard.DashboardTests.test_hidden_scope_is_explicit](../../../tests/test_dashboard.py#L227)|T|통과|F|현행|숨김 포함 전환과 대표 여행. 이름 의존 없이 visible 및 유형 설정|
|13|[test_dashboard.DashboardTests.test_sort_and_highlights_overlap](../../../tests/test_dashboard.py#L233)|T|통과|F|현행|순위·하이라이트·겹친 일정 공백. 공통 계산용 실제 여행 자료 이식|
|14|[test_dashboard.DashboardTests.test_no_data_and_missing_dates](../../../tests/test_dashboard.py#L241)|T|통과|F|현행|빈 목록과 결측 날짜의 0·미정 구분. 검토 배열 포함|
|15|[test_dashboard.DashboardTests.test_master_country_change_preserves_recorded_parent](../../../tests/test_dashboard.py#L248)|T|통과|F|현행|도시 소속 변경 후 기록 국가 유지. 현재와 당시 국가 ID 구분|
|16|[test_dashboard.DashboardTests.test_route_validation_partial_error_and_escaping](../../../tests/test_dashboard.py#L258)|T|실패|F|현행|라우트 검증·부분 HTML·오류·이스케이프와 Vary 유지. 018 로더 모의로 이관|
|17|[test_dashboard.DashboardTests.test_first_visit_detailed_filter_same_year](../../../tests/test_dashboard.py#L281)|T|통과|F|현행|같은 연도 상세 필터에서 재방문을 최초로 세지 않음. 전체 이력과 선택 자료 준비|
|18|[test_dashboard.DashboardTests.test_missing_visit_dates_with_same_year_trip](../../../tests/test_dashboard.py#L296)|T|통과|F|현행|같은 해 여행에서 미상 방문 연도 추론. 추론과 실제 최근일 구분|
|19|[test_dashboard.DashboardTests.test_ambiguous_cross_year_and_first_visit](../../../tests/test_dashboard.py#L311)|T|통과|F|현행|연말을 넘는 미상 날짜의 최초·연도 불확실성. 018 경계 자료 사용|
|20|[test_dashboard.DashboardTests.test_uncertain_order_within_same_year](../../../tests/test_dashboard.py#L335)|T|통과|F|현행|같은 해 순서 미상의 최초 후보. 전체·부분 선택 조합 보존|
|21|[test_dashboard.DashboardTests.test_continent_union_status_and_actual_visits](../../../tests/test_dashboard.py#L345)|T|통과|P|현행|대륙별 방문·상태 합집합. 도시 증거와 PICK의 실제 방문 제외 반영|
|22|[test_dashboard.DashboardTests.test_gap_respects_departure_without_end_and_overlaps](../../../tests/test_dashboard.py#L359)|T|통과|F|현행|종료 미상 출발과 중첩 여행의 공백 계산. 명시 TRIP 자료 준비|
|23|[test_dashboard.DashboardTests.test_gap_respects_return_without_start](../../../tests/test_dashboard.py#L371)|T|통과|F|현행|시작 미상 귀국일의 공백 계산. 불완전 여행 자료 유지|
|24|[test_dashboard.DashboardTests.test_domestic_only_vs_mixed_and_unknown](../../../tests/test_dashboard.py#L390)|T|통과|F|현행|국내 전용·혼합·목적지 미상 구분. 기록 국가 자료 이식|
|25|[test_dashboard.DashboardTests.test_percentage_half_up](../../../tests/test_dashboard.py#L403)|T|통과|U|현행|비율 반올림과 0 분모. 018도 사용하는 공통 percent 직접 검사|
|26|[test_dashboard.DashboardTests.test_hidden_selection_notice_and_scope_sql](../../../tests/test_dashboard.py#L409)|T|실패|F|현행|숨김 여행 안내와 후보 범위 SQL. dashboard_018.load_dashboard 모의로 이관|
|27|[test_dashboard.DashboardTests.test_read_queries_use_active_trips_and_no_link_fanout](../../../tests/test_dashboard.py#L426)|T|통과|P|현행|읽기 전용·삭제 제외·링크 행 증식 방지. 6개 쿼리 고정 대신 검토 2종 포함 8개와 목적 VIEW 내부 삭제 조건 확인|

### test_dashboard_018 · 8건

기존 계산 사례는 고정 비교 기준이다. 구 대시보드 이식분과 입력 범위가 다르므로 양쪽을 보존한다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_dashboard_018.Dashboard018Tests.test_country_filter_preserves_union_independent_of_city_status](../../../tests/test_dashboard_018.py#L30)|T|통과|U|현행|도시 상태와 무관한 국가 필터 합집합|
|2|[test_dashboard_018.Dashboard018Tests.test_life_day_inside_ordinary_range_is_priority_not_a_decision](../../../tests/test_dashboard_018.py#L43)|T|통과|U|현행|일반 기간 내 LIFE 날짜의 우선순위와 확정 구분|
|3|[test_dashboard_018.Dashboard018Tests.test_ac01](../../../tests/test_dashboard_018.py#L51)|T|통과|U|현행|AC01 확정 중복과 연도 필터 순서|
|4|[test_dashboard_018.Dashboard018Tests.test_ac02](../../../tests/test_dashboard_018.py#L63)|T|통과|U|현행|AC02 상충하는 방문 범위의 경계 보정|
|5|[test_dashboard_018.Dashboard018Tests.test_ac03](../../../tests/test_dashboard_018.py#L69)|T|통과|U|현행|AC03 다른 방문의 상한과 최초 방문 불확실성|
|6|[test_dashboard_018.Dashboard018Tests.test_ac05_change_review](../../../tests/test_dashboard_018.py#L76)|T|통과|U|현행|AC05 검토 변경에 따른 경고·집계 재계산|
|7|[test_dashboard_018.Dashboard018Tests.test_country_union_mixed_and_pick](../../../tests/test_dashboard_018.py#L87)|T|통과|U|현행|혼합 목적의 국가 합집합과 PICK|
|8|[test_dashboard_018.Dashboard018Tests.test_sentinel_and_life_calendar](../../../tests/test_dashboard_018.py#L99)|T|통과|U|현행|특수 날짜와 LIFE의 달력 제외|

### test_dashboard_018_http · 3건

check_region_recovery의 구형과 현행 호출을 분리하고 현행에서 False 덮어쓰기를 금지한다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_dashboard_018_http.Dashboard018HTTP.test_padded_sentinel_is_rejected_before_trip_write](../../../tests/test_dashboard_018_http.py#L10)|T|통과|U|현행|공백 포함 특수 날짜의 여행 저장 전 거부|
|2|[test_dashboard_018_http.Dashboard018HTTP.test_ac04_region_selection_distinguishes_db_error_from_nonexistent](../../../tests/test_dashboard_018_http.py#L20)|T|통과|L|구형|AC04 구 경로의 DB 오류와 없는 지역 구분. 명시적 False 분리|
|3|[test_dashboard_018_http.Dashboard018HTTP.test_ac04_typed_dashboard_recovery](../../../tests/test_dashboard_018_http.py#L24)|T|통과|U|현행|AC04 018 경로의 지역 오류 구별과 복구|

### test_dashboard_browser · 1건

정상과 장애 양쪽의 load_dashboard 패치 대상을 dashboard_018로 맞추고 실제 화면의 필터와 복구를 확인한다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_dashboard_browser.DashboardBrowserTests.test_desktop_and_mobile_filters](../../../tests/test_dashboard_browser.py#L17)|B|실패|F|현행|데스크톱·모바일 필터, 503 복구·모달 수정·스크롤 유지. 양쪽 로더 패치와 가짜 응답을 018 구조로 교체|

### test_locations · 17건

도시 사전 입력에서 수동 상태를 제거한다. 국가별 중복·오류 주입과 복귀 주소를 별도로 검증한다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_locations.LocationRoutesTest.test_location_list_searches_both_names_and_displays_fallback_name](../../../tests/test_locations.py#L52)|T|통과|U|현행|한영 검색과 한글명 누락 시 대체 표시|
|2|[test_locations.LocationRoutesTest.test_add_location_saves_optional_korean_name](../../../tests/test_locations.py#L80)|T|오류|P|현행|선택 한글명 저장 유지. 수동 TRIP·횟수 대신 국가·이름·대륙·pick_yn 파라미터 확인|
|3|[test_locations.LocationRoutesTest.test_edit_location_loads_and_updates_korean_name](../../../tests/test_locations.py#L103)|T|오류|P|현행|한글명 로드와 갱신 유지. STAY·수동 횟수 SQL을 018 수정 열로 교체|
|4|[test_locations.LocationModalTest.test_detail_and_edit_fragments_link_to_each_other](../../../tests/test_locations.py#L165)|T|통과|F|현행|상세와 수정 조각 왕복. STAY 모의 행을 WORK로 교체|
|5|[test_locations.LocationModalTest.test_city_detail_lists_trips_linked_to_that_city](../../../tests/test_locations.py#L188)|T|통과|U|현행|현재 도시의 연결 여행만 조회|
|6|[test_locations.LocationModalTest.test_unlimited_location_edit_and_release](../../../tests/test_locations.py#L211)|T|실패|L|구형|수동 무제한 설정·해제와 물리값 전환은 구 폼 전용|
|7|[test_locations.LocationModalTest.test_modal_edit_returns_updated_detail](../../../tests/test_locations.py#L230)|T|실패|F|현행|모달 수정 후 최신 상세 복귀. 상태 입력 제거|
|8|[test_locations.LocationModalTest.test_city_opened_from_country_keeps_return_path_through_edit_and_save](../../../tests/test_locations.py#L241)|T|오류|F|현행|국가에서 진입한 도시의 수정·저장 복귀 경로. 현행 폼 사용|
|9|[test_locations.LocationModalTest.test_modal_add_returns_created_detail](../../../tests/test_locations.py#L269)|T|실패|F|현행|모달 추가 후 생성 도시 상세 이동. 신규 ID 모의 유지|
|10|[test_locations.LocationModalTest.test_add_rejects_name_conflict_within_selected_country](../../../tests/test_locations.py#L288)|T|실패|F|현행|같은 국가 내 이름 충돌 차단. 수동 상태 없이 검사 도달|
|11|[test_locations.LocationModalTest.test_add_without_korean_name_checks_english_name_only](../../../tests/test_locations.py#L302)|T|실패|F|현행|한글명 누락 시 영문만 검사. 허용 필드로 요청|
|12|[test_locations.LocationModalTest.test_check_name_uses_selected_country](../../../tests/test_locations.py#L311)|T|통과|U|현행|선택한 국가 내에서 중복 조회|
|13|[test_locations.LocationModalTest.test_check_name_requires_a_country](../../../tests/test_locations.py#L326)|T|통과|U|현행|국가 미지정 시 중복 조회 생략|
|14|[test_locations.LocationModalTest.test_edit_checks_name_in_destination_country_and_excludes_current_city](../../../tests/test_locations.py#L333)|T|실패|F|현행|수정 대상 국가와 자기 도시 제외. 목적 국가 잠금 응답 준비|
|15|[test_locations.LocationModalTest.test_modal_add_and_edit_keep_values_when_country_does_not_exist](../../../tests/test_locations.py#L351)|T|실패|F|현행|없는 국가의 추가·수정 폼 값 보존. 구 입력 제거|
|16|[test_locations.LocationModalTest.test_database_duplicate_rolls_back_add_and_edit](../../../tests/test_locations.py#L365)|T|실패|F|현행|추가·수정 1062 취소. 실제 저장 SQL에 모의 오류 연결|
|17|[test_locations.LocationModalTest.test_unrelated_integrity_error_is_not_reported_as_duplicate](../../../tests/test_locations.py#L399)|T|실패|F|현행|중복 외 무결성 오류 전파. 유효 입력으로 저장 단계 도달|

### test_purpose_018 · 7건

목적 함수와 부모 보충의 독립 입력·정답 유지. SQL 결과로 정답을 만들지 않는다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_purpose_018.Purpose018Tests.test_purpose_priority_and_pick](../../../tests/test_purpose_018.py#L20)|T|통과|U|현행|목적 우선순위·희망지 판정|
|2|[test_purpose_018.Purpose018Tests.test_ac01_global_duplicate_before_year](../../../tests/test_purpose_018.py#L28)|T|통과|U|현행|AC01 연도 필터 이전 전체 중복 판단|
|3|[test_purpose_018.Purpose018Tests.test_ac02_clamp_known_date_before_deduplication](../../../tests/test_purpose_018.py#L38)|T|통과|U|현행|AC02 중복 판단 전 확정 날짜 범위 보정|
|4|[test_purpose_018.Purpose018Tests.test_ac03_upper_bound_of_other_visit](../../../tests/test_purpose_018.py#L46)|T|통과|U|현행|AC03 다른 방문의 상한 적용|
|5|[test_purpose_018.Purpose018Tests.test_ac05_candidates_never_auto_suppress](../../../tests/test_purpose_018.py#L53)|T|통과|U|현행|AC05 후보 단계의 자동 차감 방지|
|6|[test_purpose_018.Purpose018Tests.test_sentinel_not_a_year_and_no_name_mapping](../../../tests/test_purpose_018.py#L66)|T|통과|U|현행|특수 날짜를 연도로 보지 않고 이름 매핑 금지|
|7|[test_purpose_018.Purpose018Tests.test_parent_backfill_only_unique_within_same_trip_and_country](../../../tests/test_purpose_018.py#L74)|T|통과|U|현행|같은 여행·국가에서 유일한 부모만 보충|

### test_rating_browser · 6건

VisitMySQLTest 자료를 활성 스키마로 준비한다. 이미 확장하는 링크 사례에 중복 적용하지 않는다. 기존 여섯 화면 검사는 독립 스크립트 네 개와 별개다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_rating_browser.RatingBrowserTest.test_admin_button_styles_in_edge](../../../tests/test_rating_browser.py#L19)|E|오류|F|현행|관리 버튼 스타일. 018 사전 열과 여행 유형 준비|
|2|[test_rating_browser.RatingBrowserTest.test_rating_in_edge](../../../tests/test_rating_browser.py#L36)|E|오류|F|현행|평점 변경·취소와 화면 위치. 평가 가능 목적과 부모 연결|
|3|[test_rating_browser.RatingBrowserTest.test_travel_sort_in_edge](../../../tests/test_rating_browser.py#L76)|E|오류|F|현행|탐색기 양방향 정렬. 대표 상태·평점 VIEW 포함|
|4|[test_rating_browser.RatingBrowserTest.test_visit_details_in_edge](../../../tests/test_rating_browser.py#L100)|E|오류|F|현행|방문 메모·링크 편집. 해당 국가 회차 연결 후 화면 검증|
|5|[test_rating_browser.RatingBrowserTest.test_trip_urls_in_edge](../../../tests/test_rating_browser.py#L103)|E|통과|U|현행|019 여행 링크 편집·취소·충돌. 현재 split 예외에서 이미 018 확장 수행|
|6|[test_rating_browser.RatingBrowserTest.test_city_order_in_edge](../../../tests/test_rating_browser.py#L106)|E|오류|F|현행|같은 날 도시 순서. 명시 부모 및 동일 그룹 자료 제공|

### test_region_validation · 4건

공통 요청 자료의 옛 상태를 지우고 고정 인자 순번 대신 국가·도시별 대륙 열과 대응 값을 검사한다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_region_validation.RegionValidationTest.test_invalid_region_formats_do_not_write](../../../tests/test_region_validation.py#L43)|T|실패|F|현행|대륙 형식 오류 시 잠금·쓰기 없음. 구 상태 입력 제거|
|2|[test_region_validation.RegionValidationTest.test_unknown_region_does_not_write](../../../tests/test_region_validation.py#L54)|T|실패|F|현행|없는 대륙이면 FOR SHARE 후 무변경. 유효 018 폼 사용|
|3|[test_region_validation.RegionValidationTest.test_existing_region_is_saved_as_integer](../../../tests/test_region_validation.py#L64)|T|실패|F|현행|존재 대륙 정수 저장. 국가·도시 바인딩 위치를 현행 열 기준으로 변경|
|4|[test_region_validation.RegionValidationTest.test_missing_or_empty_region_is_saved_as_null](../../../tests/test_region_validation.py#L72)|T|실패|F|현행|빈 값 또는 누락 시 NULL 및 조회 생략. 현행 대륙 열 위치 확인|

### test_travel · 10건

동일한 JSON·정렬·예외 계약을 그대로 실행한다. 모의 조회의 한계는 visit_mysql의 실제 필터 검사로 보완한다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_travel.TravelSearchRoutesTest.test_reject_invalid_detail_filters](../../../tests/test_travel.py#L45)|T|통과|U|현행|비정상 상세 ID는 조회 전 400|
|2|[test_travel.TravelSearchRoutesTest.test_travel_page_loads](../../../tests/test_travel.py#L51)|T|통과|U|현행|탐색 화면과 필터 요소 로딩|
|3|[test_travel.TravelSearchRoutesTest.test_travel_search_returns_unified_items](../../../tests/test_travel.py#L63)|T|통과|U|현행|국가·도시 통합 JSON 구조와 표시값|
|4|[test_travel.TravelSearchRoutesTest.test_score_filters_bind_inclusive_bounds_and_combine](../../../tests/test_travel.py#L101)|T|통과|U|현행|평점 양끝 포함과 종류·상태 조건 동시 적용|
|5|[test_travel.TravelSearchRoutesTest.test_travel_sort_whitelist_and_directions](../../../tests/test_travel.py#L123)|T|통과|U|현행|정렬 허용 열·양방향과 잘못된 값 대체|
|6|[test_travel.TravelSearchRoutesTest.test_invalid_score_bounds_return_json_400_without_db](../../../tests/test_travel.py#L149)|T|통과|U|현행|잘못된 평점은 DB 없이 JSON 400|
|7|[test_travel.TravelSearchRoutesTest.test_average_display_matches_existing_half_up_policy](../../../tests/test_travel.py#L159)|T|통과|U|현행|평균 표시 반올림과 미평가 기호|
|8|[test_travel.TravelSearchRoutesTest.test_search_connection_failure_returns_json_503](../../../tests/test_travel.py#L171)|T|통과|U|현행|연결 실패 JSON 503|
|9|[test_travel.TravelSearchRoutesTest.test_search_query_or_fetch_failure_closes_connection](../../../tests/test_travel.py#L179)|T|통과|U|현행|조회·인출 오류 시 연결 종료|
|10|[test_travel.TravelSearchRoutesTest.test_search_empty_results_are_success](../../../tests/test_travel.py#L194)|T|통과|U|현행|빈 결과도 200과 빈 배열|

### test_trip_countries · 23건

FakeCursor에 lastrowid·target_id·trip_id·trip_country_id와 검토 결과를 제공한다. 오류 주입 위치와 잠금 순서를 구분한다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_trip_countries.TripCountryRoutesTest.test_city_period_boundaries](../../../tests/test_trip_countries.py#L51)|T|통과|U|현행|도시 기간이 국가 경계와 같거나 일부 미상인 경우 판정|
|2|[test_trip_countries.TripCountryRoutesTest.test_city_rejects_outside_explicit_or_automatic_visit](../../../tests/test_trip_countries.py#L62)|T|통과|U|현행|명시·자동 부모 범위 밖 도시 422와 미확정 저장 없음. 이미 018 지정|
|3|[test_trip_countries.TripCountryRoutesTest.test_country_cannot_exclude_child_date](../../../tests/test_trip_countries.py#L77)|T|통과|U|현행|국가 기간 축소 시 자식 날짜 제외 금지. 이미 018 지정|
|4|[test_trip_countries.TripCountryRoutesTest.test_detail_shows_trip_and_joined_country_list](../../../tests/test_trip_countries.py#L103)|T|통과|F|현행|여행 상세의 국가 조인·정렬. trip_type과 방문 목적 행 제공|
|5|[test_trip_countries.TripCountryRoutesTest.test_repeat_visits_group_by_dates_and_keep_unknown_cities_once](../../../tests/test_trip_countries.py#L135)|T|통과|P|현행|반복 국가의 도시 단일 귀속. 날짜 추론만으로 묶지 않고 명시 ID 또는 NULL 미확정 사용|
|6|[test_trip_countries.TripCountryRoutesTest.test_modal_city_rejects_mismatched_country](../../../tests/test_trip_countries.py#L168)|T|통과|U|현행|현재 소속이 다른 도시 요청 거부|
|7|[test_trip_countries.TripCountryRoutesTest.test_modal_trip_edit_keeps_calendar_opt_out](../../../tests/test_trip_countries.py#L178)|T|오류|P|현행|모달 여행 수정 시 비공개 유지. 유형 포함 UPDATE와 재검토 조회를 구분|
|8|[test_trip_countries.TripCountryRoutesTest.test_modal_country_commits_before_success](../../../tests/test_trip_countries.py#L190)|T|오류|F|현행|국가 추가 확정 후 성공 응답. lastrowid와 검토 응답 제공|
|9|[test_trip_countries.TripCountryRoutesTest.test_country_retry_retains_dates_and_selection](../../../tests/test_trip_countries.py#L198)|T|통과|U|현행|잠금 실패 재표시 시 날짜·선택 유지|
|10|[test_trip_countries.TripCountryRoutesTest.test_detail_adds_country_and_calculates_stayed_day](../../../tests/test_trip_countries.py#L209)|T|오류|P|현행|국가 추가 체류일 유지. 기본 INSERT와 생성 ID를 쓰는 후속 목적 UPDATE 확인|
|11|[test_trip_countries.TripCountryRoutesTest.test_detail_edits_country_and_recalculates_stayed_day](../../../tests/test_trip_countries.py#L232)|T|오류|P|현행|국가 수정 체류일 재산출. 기존 target_id와 자식·검토 조회, 기본 수정과 별도 목적 UPDATE|
|12|[test_trip_countries.TripCountryRoutesTest.test_detail_rejects_reversed_country_dates](../../../tests/test_trip_countries.py#L262)|T|통과|U|현행|국가 역전 날짜 거부|
|13|[test_trip_countries.TripCountryRoutesTest.test_independent_trip_country_menu_is_removed](../../../tests/test_trip_countries.py#L284)|T|통과|U|현행|독립 국가방문 메뉴 제거 상태|
|14|[test_trip_countries.TripCountryRoutesTest.test_trip_locations_shows_country_locations_and_trip_location_list](../../../tests/test_trip_countries.py#L289)|T|실패|F|현행|국가별 도시 후보와 방문 목록. 추가 부모 쿼리를 반영해 SQL을 의미별로 찾기|
|15|[test_trip_countries.TripCountryRoutesTest.test_trip_locations_adds_location_for_trip_and_country](../../../tests/test_trip_countries.py#L335)|T|오류|P|현행|도시 추가의 여행·국가·체류일 유지. 기본 INSERT 뒤 생성 ID로 부모·목적 UPDATE|
|16|[test_trip_countries.TripCountryRoutesTest.test_trip_locations_edits_location_for_trip_and_country](../../../tests/test_trip_countries.py#L370)|T|오류|P|현행|도시 수정의 여행·국가 범위 유지. 원본 부모 키와 목적 바인딩 반영|
|17|[test_trip_countries.TripCountryRoutesTest.test_trip_locations_rejects_location_from_another_country](../../../tests/test_trip_countries.py#L407)|T|통과|U|현행|다른 국가 도시 추가 거부|
|18|[test_trip_countries.TripCountryRoutesTest.test_visit_conflict_policy](../../../tests/test_trip_countries.py#L462)|T|통과|U|현행|동일·겹침·경계·미상 기간 함수 규칙|
|19|[test_trip_countries.TripCountryRoutesTest.test_visit_add_and_edit_reject_duplicate_and_overlap](../../../tests/test_trip_countries.py#L489)|T|오류|F|현행|추가·수정 중 중복 및 겹침 차단. 원본 키와 부모·기간 응답 분리|
|20|[test_trip_countries.TripCountryRoutesTest.test_visit_add_and_edit_allow_boundary_and_revisit](../../../tests/test_trip_countries.py#L503)|T|오류|F|현행|끝점 접촉·재방문 허용. ID와 부모·검토 자료 준비|
|21|[test_trip_countries.TripCountryRoutesTest.test_visit_unknown_dates_allowed_and_invalid_dates_rejected](../../../tests/test_trip_countries.py#L524)|T|오류|F|현행|미상 허용·잘못된 날짜 거부. NULL 체류일은 열 이름으로 확인|
|22|[test_trip_countries.TripCountryRoutesTest.test_visit_query_is_scoped_to_same_trip_and_target](../../../tests/test_trip_countries.py#L545)|T|오류|F|현행|여행·대상 범위와 편집 자신 제외. 격리 수준 SET 이후 잠금 SELECT 식별|
|23|[test_trip_countries.TimelineOrderTest.test_same_day_separates_visits_pending_and_warnings](../../../tests/test_trip_countries.py#L559)|T|통과|F|현행|같은 날 회차 분리·보류·경고. 부모 ID와 미귀속 NULL을 명시|

### test_trip_urls · 16건

expand_url_fixture를 활성 경로에서 한 번만 적용한다. 이전 링크 자료와 통계 불변, 019 누락 및 검토 전용 차단을 분리한다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_trip_urls.LinkValidation.test_boundaries_and_defaults](../../../tests/test_trip_urls.py#L49)|T|통과|U|현행|링크 길이·개수 경계와 기본값|
|2|[test_trip_urls.LinkValidation.test_invalid_rows](../../../tests/test_trip_urls.py#L59)|T|통과|U|현행|잘못된 행 거부|
|3|[test_trip_urls.TripURLs.test_migration_and_missing_schema](../../../tests/test_trip_urls.py#L89)|M|통과|U|이관|019 적용과 스키마 누락 시 동작|
|4|[test_trip_urls.TripURLs.test_schema_matches_016](../../../tests/test_trip_urls.py#L107)|M|통과|U|이관|016 링크 구조와 019 정의 대조|
|5|[test_trip_urls.TripURLs.test_diff_and_counts](../../../tests/test_trip_urls.py#L129)|M|통과|F|현행|변경분 저장과 횟수·통계 불변. 직접 호출하는 dashboard.load_dashboard를 dashboard_018로 교체|
|6|[test_trip_urls.TripURLs.test_reject_malformed_and_foreign_ids](../../../tests/test_trip_urls.py#L167)|M|통과|U|현행|잘못된 ID·다른 여행 링크 거부|
|7|[test_trip_urls.TripURLs.test_multipart_urls_field_limit](../../../tests/test_trip_urls.py#L183)|M|통과|U|현행|멀티파트 링크 필드 크기 제한|
|8|[test_trip_urls.TripURLs.test_prior_snapshot_and_stale_edits](../../../tests/test_trip_urls.py#L200)|M|통과|U|현행|기존 목록 대조와 오래된 수정 차단|
|9|[test_trip_urls.TripURLs.test_parallel_saves](../../../tests/test_trip_urls.py#L223)|M|통과|U|현행|동시 저장 충돌|
|10|[test_trip_urls.TripURLs.test_empty_lists_read_before_parallel_inserts](../../../tests/test_trip_urls.py#L240)|M|통과|U|현행|빈 목록을 먼저 읽은 두 요청의 동시 추가|
|11|[test_trip_urls.TripURLs.test_parallel_city_and_trip_links](../../../tests/test_trip_urls.py#L263)|M|통과|U|현행|도시·여행 링크 동시 변경|
|12|[test_trip_urls.TripURLs.test_rollback_after_partial_write](../../../tests/test_trip_urls.py#L285)|M|통과|U|현행|일부 쓰기 뒤 취소|
|13|[test_trip_urls.TripURLs.test_delete_wins_against_waiting_writer](../../../tests/test_trip_urls.py#L299)|M|통과|U|현행|삭제 선행 시 대기 중 저장 차단|
|14|[test_trip_urls.TripURLs.test_writer_wins_against_delete](../../../tests/test_trip_urls.py#L322)|M|통과|U|현행|저장 선행 시 후속 삭제 처리|
|15|[test_trip_urls.ExpandedURLs.test_deep_json_rejected_without_writes](../../../tests/test_trip_urls.py#L348)|M|통과|U|현행|과도하게 깊은 JSON의 무변경 거부|
|16|[test_trip_urls.ExpandedURLs.test_all_types_and_review_mode](../../../tests/test_trip_urls.py#L383)|M|통과|F|현행|네 유형 링크·통계 불변은 현행에 유지. 검토 전용 차단 절은 이관 과정에서 격리 실행|

### test_trips · 14건

등록·수정의 유형 바인딩 및 논리 삭제 전 잠금을 구분한다. 버튼 텍스트는 별도 표시 계약으로 수정한다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_trips.TripRoutesTest.test_visibility_validation](../../../tests/test_trips.py#L51)|T|통과|U|현행|달력 표시 값의 형식·중복 거부와 미저장|
|2|[test_trips.TripRoutesTest.test_visibility_checkbox](../../../tests/test_trips.py#L64)|T|통과|U|현행|추가 기본값과 편집 체크 상태|
|3|[test_trips.TripRoutesTest.test_add_trip_calculates_stayed_day](../../../tests/test_trips.py#L73)|T|실패|P|현행|등록 체류일과 이동 유지. trip_type 기본 TRIP 바인딩 추가|
|4|[test_trips.TripRoutesTest.test_add_trip_rejects_reversed_dates](../../../tests/test_trips.py#L104)|T|통과|U|현행|시작·종료 역전은 DB 접근 전 거부|
|5|[test_trips.TripRoutesTest.test_trip_list_filters_deleted_rows_and_overlapping_period](../../../tests/test_trips.py#L119)|T|통과|U|현행|삭제 제외·겹치는 기간 검색과 체류일 정렬|
|6|[test_trips.TripRoutesTest.test_edit_trip_recalculates_stayed_day](../../../tests/test_trips.py#L137)|T|실패|P|현행|수정 체류일 재계산 유지. 기존 유형·기간 조회와 목적 포함 UPDATE 확인|
|7|[test_trips.TripRoutesTest.test_delete_trip_is_soft_delete](../../../tests/test_trips.py#L176)|T|실패|F|현행|논리 삭제·목록 복귀. 첫 SQL 고정 대신 여행 잠금과 실제 UPDATE 분리|
|8|[test_trips.TripModalTest.test_list_opens_detail_without_action_column](../../../tests/test_trips.py#L209)|T|통과|U|현행|목록의 상세 진입과 작업 열 제거|
|9|[test_trips.TripModalTest.test_detail_links_to_edit_and_existing_itinerary_page](../../../tests/test_trips.py#L224)|T|실패|P|현행|표시 계약 보정. 주소 /trips/7 유지, 방문 국가 관리 → 여행 상세. 정책 변경과 별도인 1단계 이관|
|10|[test_trips.TripModalTest.test_trip_opened_from_country_returns_to_trips_tab_through_edit](../../../tests/test_trips.py#L244)|T|통과|U|현행|국가 여행 탭에서 편집 후 같은 위치 복귀|
|11|[test_trips.TripModalTest.test_trip_back_link_returns_directly_to_city_detail](../../../tests/test_trips.py#L270)|T|통과|U|현행|도시 상세에 직접 복귀하는 링크|
|12|[test_trips.TripModalTest.test_modal_add_and_edit_redirect_to_saved_detail](../../../tests/test_trips.py#L282)|T|통과|U|현행|모달 추가·수정 뒤 저장된 상세로 이동|
|13|[test_trips.TripModalTest.test_modal_validation_keeps_entered_values](../../../tests/test_trips.py#L300)|T|통과|U|현행|검증 실패 시 모달 입력 유지|
|14|[test_trips.TripModalTest.test_modal_delete_soft_deletes_and_returns_no_content](../../../tests/test_trips.py#L314)|T|실패|F|현행|모달 논리 삭제 204. SET·잠금 다음 UPDATE의 대상과 확정 검사|

### test_visit_count_views · 4건

013 전용 초기화와 명령행 출력 판정을 보존한다. 활성 제품 DB 준비와 공유하지 않는다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_visit_count_views.VisitCountViewsTest.test_live_counts](../../../tests/test_visit_count_views.py#L105)|W|통과|U|이관|013 실제 VIEW의 방문 횟수|
|2|[test_visit_count_views.VisitCountViewsTest.test_counts_and_review](../../../tests/test_visit_count_views.py#L159)|W|통과|U|이관|기존 횟수 대조 및 검토 결과|
|3|[test_visit_count_views.CountOutputTest.test_incomplete_or_wrong_counts_fail_without_retry](../../../tests/test_visit_count_views.py#L202)|T|통과|U|이관|누락·오집계 재시도 없이 실패|
|4|[test_visit_count_views.CountOutputTest.test_cli_requires_success_and_final_marker](../../../tests/test_visit_count_views.py#L217)|T|통과|U|이관|명령행 종료 성공과 마지막 표식 모두 요구|

### test_visit_delete · 12건

MemoryConnection의 SQLite 대체는 잠금 구문을 제거하며 SET과 확장 열을 지원하지 않는다. DB 사용 사례는 격리 MySQL로 옮기고 사전 거부는 독립 실행한다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_visit_delete.VisitDeletionTest.test_rating_warning_data_is_per_visit](../../../tests/test_visit_delete.py#L75)|S|오류|F|현행|회차별 평가 경고. 실제 018 여행·방문·점수 행 사용|
|2|[test_visit_delete.VisitDeletionTest.test_city_delete_preserves_repeat_and_blocks_duplicate](../../../tests/test_visit_delete.py#L82)|S|오류|F|현행|한 도시 삭제 후 재방문 유지·중복 삭제 404. 부모와 대상 잠금 검사|
|3|[test_visit_delete.VisitDeletionTest.test_empty_visit_only_and_sequence](../../../tests/test_visit_delete.py#L92)|S|오류|F|현행|빈 국가 회차만 삭제·표시 순번 갱신. 자식은 다른 회차에 연결|
|4|[test_visit_delete.VisitDeletionTest.test_children_block_country](../../../tests/test_visit_delete.py#L101)|S|오류|F|현행|연결 도시가 국가 삭제를 차단. 명시 부모와 409·무변경 확인|
|5|[test_visit_delete.VisitDeletionTest.test_unassigned_city_blocks_empty_visit](../../../tests/test_visit_delete.py#L107)|S|오류|F|현행|미확정 도시가 빈 회차도 보호. 부모 NULL로 설정|
|6|[test_visit_delete.VisitDeletionTest.test_single_visit_owns_missing_and_out_of_range_dates](../../../tests/test_visit_delete.py#L115)|S|오류|P|현행|날짜 미상·범위 밖의 단일 부모. 조회 시 자동 귀속 대신 명시 연결·미확정 구분, 원래 단일 후보 판단은 classify_parent에서 유지|
|7|[test_visit_delete.VisitDeletionTest.test_changed_master_country_warns_once_and_preserves_visit_ownership](../../../tests/test_visit_delete.py#L126)|S|오류|F|현행|현재 국가 변경 경고·과거 귀속 보존. 변경 전 부모 FK 준비|
|8|[test_visit_delete.VisitDeletionTest.test_pending_mismatch_is_not_rendered_twice](../../../tests/test_visit_delete.py#L146)|S|오류|F|현행|미확정이고 국가도 다른 도시가 중복 표시되지 않음. NULL 부모 지정|
|9|[test_visit_delete.VisitDeletionTest.test_wrong_trip_invalid_and_deleted](../../../tests/test_visit_delete.py#L160)|S|오류|F|현행|잘못된 여행·ID·삭제 여행의 400/404와 행 보존|
|10|[test_visit_delete.VisitDeletionTest.test_empty_states_and_masters](../../../tests/test_visit_delete.py#L170)|S|오류|F|현행|방문 전부 삭제 후 빈 화면 및 사전 보존. FK 순서대로 자료 구성|
|11|[test_visit_delete.VisitDeletionTest.test_reject_ambiguous_or_unconfirmed_request](../../../tests/test_visit_delete.py#L186)|S|통과|U|현행|모호한 ID·확인 없는 요청의 사전 거부. 기존 DB 대체 없이도 판정 가능한 분기|
|12|[test_visit_delete.VisitDeletionTest.test_failed_commit_rolls_back](../../../tests/test_visit_delete.py#L193)|S|오류|F|현행|확정 오류 취소. 격리 MySQL의 commit 실패 주입 후 다른 연결로 원상 확인|

### test_visit_mysql · 46건

VisitMySQLTest.setUp을 구 단계 준비와 활성 준비로 나눈다. 역적용 중 현행 API를 호출하지 않는다. 기존 두 연결의 대기·완료·최종 행 검사를 유지한다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_visit_mysql.VisitMySQLTest.test_dashboard_open_ended_year_options](../../../tests/test_visit_mysql.py#L78)|M|실패|P|현행|특수 종료일 기반 연도 후보를 LIFE·실제 관측일로 검증. 숨김 전환과 9999 제외 유지|
|2|[test_visit_mysql.VisitMySQLTest.test_dashboard_read_only_016_schema](../../../tests/test_visit_mysql.py#L95)|M|실패|L|구형|016 구조 호환 조회와 구 dashboard 직접 호출 보존. 읽기 전용·평균·링크·숨김 검증은 018 자료로도 이식|
|3|[test_visit_mysql.VisitMySQLTest.test_visit_details](../../../tests/test_visit_mysql.py#L133)|M|오류|F|현행|도시 메모·링크 CRUD와 버전. 부모·점수·목적 자료 준비|
|4|[test_visit_mysql.VisitMySQLTest.test_city_change_warnings_and_title_validation](../../../tests/test_visit_mysql.py#L208)|M|오류|F|현행|도시 교체 경고·제목 검증. 기존 메모와 평가가 있는 연결 회차 준비|
|5|[test_visit_mysql.VisitMySQLTest.test_link_dates](../../../tests/test_visit_mysql.py#L252)|M|오류|F|현행|링크 날짜 범위 및 기간 변경 후 처리. 유효한 부모와 날짜 제공|
|6|[test_visit_mysql.VisitMySQLTest.test_visit_details_race_and_rollback](../../../tests/test_visit_mysql.py#L312)|M|오류|F|현행|도시 상세 경합·실패 시 복구. 동일 018 스키마의 별도 연결 사용|
|7|[test_visit_mysql.VisitMySQLTest.test_visit_details_migration](../../../tests/test_visit_mysql.py#L344)|M|통과|U|이관|016 메모·URL 추가·역적용·재적용과 FK 갱신. 기존 이관 환경 보존|
|8|[test_visit_mysql.VisitMySQLTest.test_travel_detail_filters](../../../tests/test_visit_mysql.py#L366)|M|실패|P|현행|여행·도시·국가 검색 교집합. 실제 방문이 있는 WANT 필터는 대표 TRIP으로, 순수 PICK은 실제 방문과 분리|
|9|[test_visit_mysql.VisitMySQLTest.test_calendar_detail_filters](../../../tests/test_visit_mysql.py#L397)|M|실패|F|현행|달력 상세 필터 조합. 공개 여행과 목적 VIEW 준비|
|10|[test_visit_mysql.VisitMySQLTest.test_calendar_uses_country_recorded_on_city_visit](../../../tests/test_visit_mysql.py#L444)|M|실패|F|현행|달력의 과거 국가 기준 유지. 도시 이전 전 기록 국가와 부모 유지|
|11|[test_visit_mysql.VisitMySQLTest.test_calendar_migration_and_rollback](../../../tests/test_visit_mysql.py#L459)|M|통과|U|이관|012 달력 열 기본값·제약·중복 적용·복구|
|12|[test_visit_mysql.VisitMySQLTest.test_personal_calendar_transfer](../../../tests/test_visit_mysql.py#L488)|M|통과|U|이관|일회성 숨김 이관 대상·삭제 여부·영향 행 수. 합성 DB 한정|
|13|[test_visit_mysql.VisitMySQLTest.test_calendar_visibility_round_trip](../../../tests/test_visit_mysql.py#L511)|M|오류|F|현행|추가·수정·재조회 공개 여부 일치. TRIP 및 유효 날짜 사용|
|14|[test_visit_mysql.VisitMySQLTest.test_delete_only_empty_repeat](../../../tests/test_visit_mysql.py#L610)|M|실패|F|현행|비어 있는 반복 회차만 삭제. 다른 회차에 도시 연결|
|15|[test_visit_mysql.VisitMySQLTest.test_pending_city_blocks_both_repeats](../../../tests/test_visit_mysql.py#L620)|M|실패|F|현행|보류 도시가 양쪽 회차 모두 보호. NULL 부모 사용|
|16|[test_visit_mysql.VisitMySQLTest.test_rating_lifecycle](../../../tests/test_visit_mysql.py#L638)|M|오류|F|현행|평가 생성·갱신·취소. 목적 VIEW의 평가 가능한 방문|
|17|[test_visit_mysql.VisitMySQLTest.test_score_lock_timeout_and_deadlock](../../../tests/test_visit_mysql.py#L681)|M|오류|F|현행|평가 잠금 초과·교착 시 409 및 기존 점수 보존. 격리 연결 사용|
|18|[test_visit_mysql.VisitMySQLTest.test_live_counts_across_lists_details_and_search](../../../tests/test_visit_mysql.py#L704)|M|오류|P|현행|실시간 0→2→1→2와 물리값 무시 유지. 수동 무제한 저장 부분은 구 검증에 보존하고 현행은 LIFE 계산으로 확인|
|19|[test_visit_mysql.VisitMySQLTest.test_count_sort_ignores_reversed_legacy_order](../../../tests/test_visit_mysql.py#L749)|M|실패|F|현행|역순 물리 횟수를 무시한 정렬. 사전 추가에서 수동 상태 제거|
|20|[test_visit_mysql.VisitMySQLTest.test_score_half_up_and_distinct_trips](../../../tests/test_visit_mysql.py#L764)|M|오류|F|현행|반올림 및 서로 다른 여행 수. 실제 목적과 다회차 평가 준비|
|21|[test_visit_mysql.VisitMySQLTest.test_travel_search_score_bounds_and_soft_delete](../../../tests/test_visit_mysql.py#L777)|M|실패|F|현행|검색 평점 경계와 논리 삭제 반영. 평가 가능한 방문 조성|
|22|[test_visit_mysql.VisitMySQLTest.test_score_race](../../../tests/test_visit_mysql.py#L820)|M|오류|F|현행|동시 평가 결과와 단일 점수. 동일 대상·별도 연결|
|23|[test_visit_mysql.VisitMySQLTest.test_score_sort_before_rounding](../../../tests/test_visit_mysql.py#L834)|M|오류|F|현행|표시 전 원평균 순서. 018 상태와 점수 자료 구성|
|24|[test_visit_mysql.VisitMySQLTest.test_score_target_change_and_sort](../../../tests/test_visit_mysql.py#L862)|M|오류|F|현행|대상 변경 확인·평가 정리·정렬. 변경 가능한 부모와 검토 없는 자료|
|25|[test_visit_mysql.VisitMySQLTest.test_score_migration_rollback](../../../tests/test_visit_mysql.py#L911)|M|오류|F|이관|014 점수 이관 복구. 구 스키마에서는 점수 준비를 직접 수행하고 현행 평가 API는 별도 확인|
|26|[test_visit_mysql.VisitMySQLTest.test_score_partial_ddl_recovery](../../../tests/test_visit_mysql.py#L958)|M|오류|F|이관|014 부분 DDL 실패·재개. 준비용 rate 호출을 구 단계 합성 행으로 교체|
|27|[test_visit_mysql.VisitMySQLTest.test_score_cascade](../../../tests/test_visit_mysql.py#L1013)|M|실패|F|현행|방문 삭제에 따른 평가 연쇄 삭제. 부모 FK와 점수 준비|
|28|[test_visit_mysql.VisitMySQLTest.test_country_delete_serializes_city_add](../../../tests/test_visit_mysql.py#L1059)|M|실패|F|현행|국가 삭제 우선일 때 도시 추가와 직렬화. 018 잠금 SQL 관찰 지점 조정|
|29|[test_visit_mysql.VisitMySQLTest.test_city_add_serializes_country_delete](../../../tests/test_visit_mysql.py#L1062)|M|실패|F|현행|도시 추가 우선일 때 국가 삭제 차단. 같은 여행의 별도 연결 유지|
|30|[test_visit_mysql.VisitMySQLTest.test_different_trips_can_save_countries_concurrently](../../../tests/test_visit_mysql.py#L1091)|M|실패|F|현행|다른 여행 국가 추가 병행. SET 이후 부모 잠금과 기간 검사 동기화|
|31|[test_visit_mysql.VisitMySQLTest.test_different_trips_can_save_cities_concurrently](../../../tests/test_visit_mysql.py#L1094)|M|실패|F|현행|다른 여행 도시 추가 병행. 명시 회차·기간 검사 동기화|
|32|[test_visit_mysql.VisitMySQLTest.test_different_trips_can_edit_countries_concurrently](../../../tests/test_visit_mysql.py#L1097)|M|실패|F|현행|다른 여행 국가 수정 병행. 원본 대상 및 기간 확인|
|33|[test_visit_mysql.VisitMySQLTest.test_different_trips_can_edit_cities_concurrently](../../../tests/test_visit_mysql.py#L1100)|M|실패|F|현행|다른 여행 도시 수정 병행. 연결 부모와 최종 날짜 확인|
|34|[test_visit_mysql.VisitMySQLTest.test_edit_excludes_its_own_period](../../../tests/test_visit_mysql.py#L1103)|M|오류|F|현행|수정에서 자기 기간 제외. 원본 방문 ID 유지|
|35|[test_visit_mysql.VisitMySQLTest.test_edit_rejects_overlap_with_another_visit](../../../tests/test_visit_mysql.py#L1114)|M|오류|F|현행|수정 시 다른 방문과의 겹침 거부. 두 회차 지정|
|36|[test_visit_mysql.VisitMySQLTest.test_same_trip_rejects_simultaneous_duplicate](../../../tests/test_visit_mysql.py#L1166)|M|실패|F|현행|동시 동일 방문 한 건만 확정. 같은 여행 행 관찰|
|37|[test_visit_mysql.VisitMySQLTest.test_same_trip_rejects_simultaneous_overlap](../../../tests/test_visit_mysql.py#L1170)|M|실패|F|현행|동시 겹치는 기간의 중복 확정 방지. 같은 여행 대기 확인|
|38|[test_visit_mysql.VisitMySQLTest.test_parent_lock_timeout_rolls_back_and_preserves_add_input](../../../tests/test_visit_mysql.py#L1174)|M|오류|F|현행|부모 잠금 초과 시 추가 취소와 입력 보존. 실제 부모 SELECT에서 대기|
|39|[test_visit_mysql.VisitMySQLTest.test_edit_lock_timeout_rolls_back_and_preserves_input](../../../tests/test_visit_mysql.py#L1196)|M|오류|F|현행|수정 대기 초과 취소와 입력 보존. 추가 SQL 이후 대상 쿼리 식별|
|40|[test_visit_mysql.VisitMySQLTest.test_edit_deadlock_rolls_back_and_preserves_input](../../../tests/test_visit_mysql.py#L1223)|M|오류|F|현행|수정 교착 시 취소와 입력 보존. 같은 실패 지점 유지|
|41|[test_visit_mysql.VisitMySQLTest.test_null_dates_render_as_empty_inputs_and_missing_dates](../../../tests/test_visit_mysql.py#L1267)|M|오류|F|현행|NULL 날짜의 빈 입력·미상 표시. 특수 날짜와 구분|
|42|[test_visit_mysql.VisitMySQLTest.test_order_after_country_period_merge](../../../tests/test_visit_mysql.py#L1321)|M|오류|P|현행|국가 기간 변경만으로 NULL 부모가 재귀속되지 않음. 구 자동 병합은 보존하고 명시 재연결 뒤 순서 검증|
|43|[test_visit_mysql.VisitMySQLTest.test_order_rollback_after_save](../../../tests/test_visit_mysql.py#L1339)|M|오류|F|이관|015 저장 후 역적용·재적용과 점수 유지. 지원 스키마에서 API 전후 검사, 역적용 중에는 SQL만 사용|
|44|[test_visit_mysql.VisitMySQLTest.test_order_on_country_locations_page](../../../tests/test_visit_mysql.py#L1357)|M|오류|F|현행|국가별 방문 도시 관리 화면 순서. 명시 회차 준비|
|45|[test_visit_mysql.VisitMySQLTest.test_order_excludes_same_day_country_mismatch](../../../tests/test_visit_mysql.py#L1365)|M|오류|F|현행|같은 날 국가 불일치 도시의 순서 제외. 기록 국가 유지|
|46|[test_visit_mysql.VisitMySQLTest.test_city_order](../../../tests/test_visit_mysql.py#L1382)|M|오류|F|현행|순서 그룹·버전·저장·오류 보존. 동일 회차와 보류 도시 분리|

### test_world_map · 4건

정적 자료 대조와 Node 오프라인 렌더링을 유지한다. Node 누락은 실행 전 실패다.

|번호|테스트 ID와 원본 위치|조건|진단|분류|주 실행군|검증 목적과 조치|
|---:|---|---|---|---|---|---|
|1|[test_world_map.WorldMapAssetTests.test_unique_exact_keys_and_geometry](../../../tests/test_world_map.py#L21)|T|통과|U|현행|지도 키 유일성·정확한 연결과 도형|
|2|[test_world_map.WorldMapAssetTests.test_independent_regions_and_microstates](../../../tests/test_world_map.py#L31)|T|통과|U|현행|독립 지역·미소국 표현|
|3|[test_world_map.WorldMapAssetTests.test_csv_matches_json_for_manual_entry](../../../tests/test_world_map.py#L39)|T|통과|U|현행|수동 입력 CSV와 JSON 일치|
|4|[test_world_map.WorldMapAssetTests.test_echarts_render_offline_and_marker_colors](../../../tests/test_world_map.py#L47)|N|통과|U|현행|오프라인 ECharts SVG 생성과 표식 색상|

<a id="rules"></a>

## 5. 기대 변경의 근거와 혼합 검증 보존

번호는 각 모듈의 소스 순번이다. 아래 기준을 적용하되 기존 검사문을 지워 통과시키지 않는다.

1. **국가·도시** — [app.master_018_values](../../../app.py#L96)는 visit_status나 unlimited_visit_yn을 제출하면 거부한다. countries 9·11·12와 locations 2·3은 이름·중복·저장 여부 검사를 유지하면서 허용 필드와 거부 이유를 변경한다. STAY → WORK, WANT → PICK은 해당 사례의 의도를 살리는 자료 선택이다. 문자열을 일괄 치환하지 않는다. 실제 방문이 있으면 희망과 대표 목적을 구별한다. countries 10·13, locations 6은 유효한 수동 저장 자체를 보는 과거 증빙이다.
2. **여행·방문 저장** — [app.py](../../../app.py)의 trip_type, visit_purpose, trip_country_id 바인딩을 확인한다. trips 3·6과 trip_countries 7·10·11·15·16은 원래 체류일·공개 여부·대상 ID까지 대조한다. SET 문이 추가돼도 단순히 마지막 SQL만 검사하지 않는다. 트랜잭션 시작, 부모 잠금, 검증, 쓰기, 확정 또는 취소 순으로 호출 기록을 대조한다. trip_countries 5, visit_delete 6, visit_mysql 42는 [classify_parent](../../../purpose_018.py#L140)의 후보 판정과 저장된 연결의 표시를 구분한다. 단일 후보·날짜 미상·범위 밖·복수 후보별 구 판정은 원본 비교에 남기고 명시 연결과 NULL 보류의 차이를 확인한다.
3. **통계와 탐색** — [dashboard_018.load_dashboard](../../../dashboard_018.py#L13)는 여행 유형과 목적 VIEW 두 개, 국가·도시 검토 목록을 읽는다. [build_dashboard](../../../dashboard_018.py#L129)와 [목적 계산](../../../purpose_018.py)을 기준으로 dashboard 1·2·5·8·9·10·21·27 및 visit_mysql 1·8·18의 입력과 기대를 대조한다. LIFE는 특수 종료일 문자열로 추정하지 않는다. 일반 여행 지표, 국가 여행 단위, 도시 방문 사건, 관측 연도, 대표 상태를 별도 검산한다. 겹침 후보만으로 방문을 빼지 않으며 확정 쌍의 공통 관측 범위를 벗어난 방문은 보존한다. 원본 행·평점에 대한 검사는 유지한다. SQL 8개는 현재 자료 구성을 확인하는 보조 기준이며 핵심은 두 검토 결과, 삭제 제외 및 링크 개수에 따른 행 증식 방지다. 테스트의 기대값은 입력 사례로 직접 산출하고 제품 함수 반환값을 정답으로 재사용하지 않는다.
4. **버튼 1건** — [test_trips의 상세 링크 검사](../../../tests/test_trips.py#L234)에서 [상세 템플릿](../../../templates/trips/_detail.html#L15)의 표시와 맞춰 `href="/trips/7">방문 국가 관리</a>`의 텍스트만 `여행 상세`로 교체할 계획이다. 제목의 같은 문구만 찾아 통과하지 않도록 링크 대상을 함께 검증한다. 수정·삭제·확인·복귀와 요약 검사는 그대로 둔다. 018 정책과 독립된 기존 실패다. 해당 메서드 → trips 전체 → 전체 회귀 순으로 확인한다.
5. **혼합 검사** — visit_mysql 2는 016 조회 원본을 구형에 보존하고 활성 DB의 읽기 전용·평균·숨김·링크 불변 부분도 현행에서 확인한다. 18의 수동 무제한, 42의 구 자동 재귀속은 과거 조건으로 분리한다. 25·26은 014 복구 준비에 현행 평가 API 대신 해당 단계의 합성 점수 행을 사용하며 API 검증은 16 등에서 유지한다. 43은 015 역적용 전후의 지원 버전에서만 API를 검사한다. trip_urls 16은 활성 네 유형과 검토 전용 차단을 별도 프로세스로 나눈다. dashboard_018_http 2의 강제 False는 구형으로 옮기고 3의 현행 복구를 독립 유지한다. 각 분리 절에 원본 ID와 하위 시나리오를 연결하고 양쪽 모두 성공해야 원본 한 건이 완료된다.

<a id="runner"></a>

## 6. 전체 회귀 실행 체계

**제안 인터페이스** — 승인 후에만 `python tests/run_regression.py --mode 018-full`을 추가한다. 현재 지원 명령은 default와 018-split뿐이다. 비교 기간에는 두 명령을 기준 재현에만 사용한다. 전환 승인 후 전체 회귀 기본 경로에서 LEGACY, SplitResult 및 링크 예외를 제거한다. 제품의 모드 구현 제거는 이 설계의 대상이 아니다.

|독립 실행 단위|원본 주 ID|시작 상태와 판정|
|---|---:|---|
|현행|234|앱을 가져오기 전 ENABLED=1, REVIEW_ONLY=0. 활성 DB 준비 후 경로·화면·공통 계산 검사. 구 모드로의 자동 재시도 금지|
|이관|21|버전별 빈 임시 DB에서 적용 전·후, 중단·재개·역적용·차단 검사. 필요한 단계에만 모드 지정. 검토 전용은 쓰기 허용 여부를 구분하는 별도 실행|
|구형 보존|5|기준 커밋의 구 화면과 과거 자료를 격리해 유지. 현행에 False를 주입하지 않는다. 9절의 고정 SHA에서 별도 재현하며 4단계 이후 정기 회귀에서 분리|
|독립 Edge|4개 스크립트|현행 018 실행군에 연결하되 메서드 수와 별도 보고|

### 실행 순서

1. 부모 실행기가 1단계 고정 환경, MySQL 실행 파일, Node 패키지, Edge 실행 가능 여부를 검사한다. 누락 시 실패 종료한다. 모든 자식은 저장소 루트에서 시작한다. 개인 환경 파일·기존 DB로 대체하지 않는다.
2. 수집 전에 TRAVEL_TEST_MYSQL, TRAVEL_TEST_EDGE, TRAVEL_TEST_DASHBOARD_BROWSER를 1로 지정하고 MYSQL_BIN과 브라우저 경로는 2절의 정식 환경 변수로 전달한다. 모드 변수 전체 이름은 TRAVEL_018_ENABLED, TRAVEL_018_REVIEW_ONLY다. 모드별 새 프로세스를 사용해 모듈 캐시·설정 누출을 막는다. 실행 전후 앱 설정과 내부 patch·직접 import를 대조한다. 공유 percent 등은 허용하고 구 load_dashboard·build_dashboard 호출은 현행에서 금지한다.
3. 각 프로세스 안에서 private_mysql 보호를 시작한 뒤 tests를 수집한다. 자식은 부모의 연결 제한을 자동 상속하지 않는다. 임시 데이터 디렉터리와 루프백 전용 동적 포트를 확인하고 개인 DB 포트·외부 주소를 거부한다. 013 명령행 검사는 독립 파이프를 유지한다. 전체 ID 목록과 실행군별 명시 목록의 합집합·중복·누락을 비교한 뒤 해당 ID만 실행한다.
4. [VisitMySQLTest](../../../tests/test_visit_mysql.py)의 기존 초기화와 [expand_url_fixture](../../../tests/test_trip_urls.py#L25)를 분리 재사용한다. 기본 자료 → apply_expand → migrate_data(합성 LIFE ID 명시, 없으면 빈 목록) → backfill_city_parents → create_review_tables → create_views 순으로 준비한다. 기존 자료 이관이 목적이면 보충 전에 넣고, 그 뒤 추가하는 방문은 유형·목적·부모 또는 보류를 명시한다. 목적 VIEW와 검토 테이블을 실제 조회해 확인한다. 이미 확장된 사례는 두 번 실행하지 않는다. 이관 테스트 전체에 최신 초기화를 일괄 적용하지 않는다.
5. 원본 ID마다 시작·종료 및 하위 검사 결과를 수집한다. 모듈 로딩 실패, 준비·정리 오류, 누락, 중복, 예상 실패 처리로 숨긴 실패, **Skip 하나라도** 실패 종료한다. 기존 `count < 260` 검사만으로는 누락과 추가가 상쇄될 수 있다. 분할 시 원본 260개 대응표와 실제 실행 수를 함께 보고한다. 하위 시나리오 누락도 실패다.
6. 서로 독립적인 실행군은 실패해도 안전하게 계속 수집한다. 격리 확인 실패 시 DB 작업을 시작하지 않는다. 제한 시간 초과 시 해당 자식과 브라우저를 종료하고 서버·스레드·연결·임시 DB를 정리한다. 모든 필수 실행군과 정리 결과가 성공할 때만 종료 코드 0을 반환한다.

### 별도 브라우저 4종

기존 rating_browser 6건, dashboard_browser 1건 및 world_map의 Node 렌더링은 이미 260건에 포함된다. 아래 네 파일만 별도 실행 목록에 넣는다. Node Playwright의 msedge 채널을 사용한다.

|스크립트|준비·화면 크기(px)|성공 조건|
|---|---|---|
|[city-period](../../../tests/city-period-edge.cjs)|서버 인자 없이 루트에서 setContent 및 static/js/city-period.js 로드, 기본 1280×720|도시 기간 입력과 경계 처리|
|[detail-close](../../../tests/detail-close-edge.cjs)|로컬 /travel·/calendar, 폭 1440·390·320, 높이 850|상세 닫기·초점·재열기와 가로 넘침 검사|
|[calendar-filters](../../../tests/calendar-filters-edge.cjs)|/calendar, 폭 1280·375·320, 높이 850|태그·월 이동·일 선택·초기화|
|[travel-filters](../../../tests/travel-filters-edge.cjs)|/travel, 같은 세 크기|여행·지역·국가·도시 필터 조합과 결과 수·배치|

서버가 필요한 세 종은 각각 새 합성 자료와 app.get_connection 대체를 먼저 준비하고 make_server로 127.0.0.1의 빈 포트에 바인딩한다. 준비 응답 확인 뒤 기본 URL을 Node 인자로 전달한다. 공개 TRIP 두 건, 지역 한 개, 국가 네 개와 각 도시 한 개, 여행마다 국가·도시 두 쌍, 두 번째 여행 ID 2와 부모 연결을 고정한다. 달력은 월 이동 후에도 선택할 날짜가 있도록 5월 등 탐색 가능한 달로 검증한다. 실제 필터별 응답 건수와 날짜를 사전 점검한다. 스크립트별 제한 시간은 기존 Edge 방식에 맞춰 우선 180초로 두고 종료 코드·실패 화면 크기·표준 오류를 기록한다. 실행 누락이나 한 크기 실패도 전체 실패다.

<a id="gates"></a>

## 7. 2단계 위험과 단계별 완료 기준

|승인 후 순서|주요 위험|완료 증거|
|---|---|---|
|① 기준 동결·버튼 보정|문구만 맞고 경로가 틀림|원본 ID 260개와 하위 사례 대응표 확보, 버튼 단독·모듈 통과 및 기존 두 실행 방식 260/260 재확인(버튼 보정 직후, 모드 전환 전)|
|② 준비 환경 분리|이관 전 자료 오염·중복 확장·연결 누출|이관 21·구형 5 주 ID와 혼합 절의 재현, 임시 DB 정리, 실행 순서를 바꿔도 결과 동일|
|③ 018 현행 전환|모의 응답으로 잘못된 통과, 예상값 약화, 경합 검사 소실|U부터 F·P 순으로 이식. 현행 234 주 ID 및 혼합 절 통과, P별 이전·변경 기대값과 근거 검토, 원래 오류 주입·취소·최종 행 확인 유지|
|④ 전체 실행 검증|스크립트 누락·브라우저 시간 초과·환경별 차이|1단계 두 Python 환경에서 각각 원본 260/260 및 독립 4/4, 실패·오류·Skip·누락 0. 재실행 결과와 정리 확인. 목록 누락·실행 파일 미지정 시 실패 종료 확인|

어느 단계든 근거가 불충분하면 해당 원본을 보존하고 전환 완료 판정을 보류한다. 기존 집계·잠금 검사 이식까지만 포함한다. E·G 신규 검증 보강은 3단계로 남긴다. 이번 2-1에서는 실행기·테스트·제품·개인 DB를 변경하지 않았으며 위 완료 기준은 아직 달성 결과가 아니다.

<a id="review"></a>

## 8. 독립 리뷰 반영 기록

독립 리뷰는 보고서 기준이다. 아래 판단은 기준 SHA의 소스, 실제 수집 결과 및 별도 진단을 대조한 결과다. 1~7절의 개요를 다음 기준으로 구체화한다.

|항목|결정|확인 근거|반영 위치|
|---|---|---|---|
|R1|수용|구 수동 입력과 구 로더는 호환 코드 삭제 후 현재 소스에서 재현할 수 없다. 기준 버전에서 해당 검사 실행을 확인했다.|6·7·9절|
|R2|수용|복수 SQL로 나뉜 쓰기와 표시 계약을 구분해야 한다. 27건이 모두 업무 결과 변경은 아니다.|4·5·10절|
|R3|수용|FakeCursor의 응답 소진 기본값이 정상적인 빈 조회와 같아 잘못된 순서가 가려질 수 있다.|11절|
|R4|수용|실제 수집 ID와 LEGACY 소속을 대조했다. AC04가 11개 밖의 한 건이다.|3·9절|
|R5|수용|현재 실행기의 최소 개수 검사와 성공 여부만으로 별도 프로세스 누락을 잡을 수 없다. 브라우저 장애를 재현했다.|6·12절|

<a id="history"></a>

## 9. R1·R4 — 원본 집계와 과거 버전 재현

### 수집 결과 대조

기준 SHA에서 [실행기 main](../../../tests/run_regression.py#L101)과 같은 unittest.defaultTestLoader.discover('tests')를 사용했다. 환경 파일을 끄고 DB 연결을 차단한 수집 전용 프로세스에서 필수 변수와 사용하지 않는 임시 설정값을 먼저 공급했다. 각 TestSuite를 재귀 순회한 test.id()와 4절 원본 ID의 **출현 횟수까지** 비교했다. 로더 오류·중복·누락·추가 모두 0건이다. pytest 기준 수집이나 파일명 추정은 사용하지 않았다.

|원본 소속|U|F|P|L|R|현행|이관|구형|합계|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|LEGACY 11개|49|104|27|4|0|174|6|4|184|
|그 외 9개|67|8|0|1|0|60|15|1|76|
|20개 전체|116|112|27|5|0|234|21|5|260|

교차 검산 결과는 현행 U98+F109+P27, 이관 U18+F3, 구형 L5다. 하위 검사, 별도 Edge 4종 및 재현을 위한 중복 실행은 합계에 더하지 않는다.

|구형 원본 ID|보존 목적|
|---|---|
|[test_countries.CountryModalTest.test_unlimited_country_edit_preserves_null](../../../tests/test_countries.py#L200)|국가 무제한·NULL|
|[test_countries.CountryModalTest.test_valid_visit_status_saved_on_add_and_edit](../../../tests/test_countries.py#L247)|국가 수동 상태 저장|
|[test_locations.LocationModalTest.test_unlimited_location_edit_and_release](../../../tests/test_locations.py#L211)|도시 무제한 설정·해제|
|[test_visit_mysql.VisitMySQLTest.test_dashboard_read_only_016_schema](../../../tests/test_visit_mysql.py#L95)|016 스키마 읽기 전용 통계|
|[test_dashboard_018_http.Dashboard018HTTP.test_ac04_region_selection_distinguishes_db_error_from_nonexistent](../../../tests/test_dashboard_018_http.py#L20)|AC04 구 로더의 지역 오류·복구|

마지막 AC04는 [명시적으로 False를 설정](../../../tests/test_dashboard_018_http.py#L20)한다. 바로 다음 메서드는 True에서 같은 복구 시나리오를 수행한다. 구 경로만 별도 보존하며 현행 018 복구 검사는 계속 필수다.

### 보존 절차와 합격선

- 기준은 `c41b8a09d2574fc1622bb286c2f3e5fe1cc7e499`다. 브랜치 최신값을 따라가지 않는다. 구현 시 해당 Git 객체를 검증하고 git archive로 임시 폴더에 풀어 당시 제품·테스트·마이그레이션·잠금 파일을 한 세트로 보존한다. 보관본 해시와 SHA, Python·MySQL 버전, 선택 ID, 실행 시각·결과·오류 및 원본 대응표를 함께 기록한다. 복원 가능성을 확인하기 전에는 4단계 제거를 완료 처리하지 않는다.
- 별도 프로세스의 작업 폴더와 import 경로는 보관본으로 제한하고 app·tests 모듈의 실제 파일 위치도 확인한다. 1단계 고정 환경, ENABLED=0, REVIEW_ONLY=0, dotenv 차단 및 보관본 private_mysql을 사용한다. 테스트용 설정을 먼저 넣고 tests를 경로에 추가한 뒤 loadTestsFromNames로 위 5건과 visit_mysql 18·42 원본 전체를 선택한다. 공유 서버·개인 DB·현행 준비 스키마를 쓰지 않는다. 이 과정을 위해 현행 제품에 호환 분기나 구 모듈을 남기지 않는다.
- **이번 확인** — 기준 SHA와 추적 파일 차이가 없는 현재 작업 트리에서 Python 3.12.14, 임시 MySQL 9.7.0으로 이 7개 메서드를 선택 실행했다. 통과 7, 실패·오류·Skip 0. 보관본 추출 후 재실행은 향후 검증 항목이다.
- **2단계 완료** — 현행 234와 이관 21, 구형 5의 원본 260개 모두 충족하고 별도 Edge 4/4도 통과해야 한다. 과거 재현 작업은 구형 5개와 혼합 2개의 과거 절을 위해 실제 7개를 실행한다. 11절의 분리 절도 모두 필수다. 두 Python 환경별로 실패·오류·누락·Skip 0을 확인한다.
- **4단계 제거 시점** — 2단계의 과거 검증 기록과 보관본을 대조하고 독립 복원 7/7을 확인한다. 현행에서 False 설정과 구 제품 import가 없어야 한다. 이관의 옛 DB 준비와 구 모드 실행은 구분한다. 구 모드 진입 자체를 단언한 절은 보관본에 이력으로 남기고 현행에는 여전히 유효한 검토·진입 차단을 유지한다.
- **4단계 이후 정기 회귀** — 이 기준 집합에서 현행 234+이관 21=255개 주 ID, 구형에서 이식한 현행 절을 포함한 모든 활성 하위 검사와 Edge 4종이 필수다. 3단계 이후 추가·분할된 실제 ID는 승인 목록에 더한다. 고정 숫자 255만으로 판정하지 않는다. 구형 5건은 별도 이력 목록으로 이동하고 Skip으로 표시하지 않는다. 과거 재현 요청 시에는 7/7과 누락·Skip 0을 독립 판정한다. 과거 성공으로 현행 실패를 상쇄할 수 없다.

<a id="expected"></a>

## 10. R2 — 기대 계약 대조표

각 행의 링크는 4절과 같은 원본 메서드다. **정책·저장·조회 계약 26건과 표시 현행화 1건**이다. 같은 결과를 새 열 또는 새 판정 근거로 입증하는 경우도 P에 포함했다. 아래는 제안한 자료에 한정한 예상값이다. 변경 전 단언마다 유지·대체·과거 이력 위치를 기록하고 독립 계산과 다르면 원인을 재조사한다. 실행 결과를 복사하거나 허용 범위를 넓혀 맞추지 않는다.

### 10.1 국가·도시 5건

[수동 필드 거부](../../../app.py#L96) · [국가 수정](../../../app.py#L940) · [도시 추가](../../../app.py#L1277) · [도시 수정](../../../app.py#L1427). 아래에서 ∅는 SQL NULL이다.

|원본|관련 정책|기존 기대|018 기대|보존할 목적|
|---|---|---|---|---|
|[test_countries.CountryModalTest.test_modal_save_commits_and_redirects_to_updated_detail](../../../tests/test_countries.py#L184)|사전과 대표 목적 분리|Japan·일본, STAY,N,N,2,1 및 체류 3|같은 이름, 대륙 2, 희망 N, 지도 ∅, ID 1. 재조회 WORK이면 출장 3|확정 후 303과 최신 상세|
|[test_countries.CountryModalTest.test_invalid_unlimited_flag_does_not_write](../../../tests/test_countries.py#L216)|수동 무제한 금지|무제한 방문 여부 확인 안내|기존 잘못된 값으로도 ‘018 방문 상태는 실제 방문 기록에서 자동 집계됩니다.’ 안내|INSERT·확정 없음|
|[test_countries.CountryModalTest.test_invalid_visit_status_rejected_on_add_and_edit](../../../tests/test_countries.py#L226)|수동 상태 금지|방문 상태 선택 안내|추가·수정 모두 위 자동 집계 안내, 200|모든 잘못된 입력별 INSERT·UPDATE·확정 없음|
|[test_locations.LocationRoutesTest.test_add_location_saves_optional_korean_name](../../../tests/test_locations.py#L80)|사전 추가 열|1,Seoul,서울,TRIP,0,N,1|1,Seoul,서울,1,N|한글명 선택 저장, 302·확정|
|[test_locations.LocationRoutesTest.test_edit_location_loads_and_updates_korean_name](../../../tests/test_locations.py#L103)|사전 수정 열|1,Busan,부산,STAY,N,N,1,1|1,Busan,부산,1,N,1|한글명 조회·수정, 대상 ID·302·확정|

### 10.2 대시보드 8건

[연도와 목적](../../../dashboard_018.py#L129) · [대표 상태](../../../dashboard_018.py#L41) · [재방문 분모](../../../dashboard_018.py#L280) · [사건 계산](../../../purpose_018.py#L242). 원본 fixture의 여행 3은 WORK, 5와 추가 무기한 여행 70·71·80은 LIFE, 나머지는 TRIP으로 두고 방문은 여행 목적을 따르되 여행 4의 국가·도시 방문만 LIFE로 지정한다. 희망지는 pick_yn=Y, 기존 TRIP 사전값만 legacy_status=TRIP으로 둔다. 21번은 원본의 상태 조정 후 이 규칙을 적용한다. 기존 9999는 경계 입력으로만 사용한다. 7개 계산 사례는 원본과 별도 메모리 복사본으로 대조했다. 아래 수치는 이 자료의 방문 ID·관측 연도·목적을 근거로 하며 저장할 테스트에서 제품 계산을 정답 생성기로 쓰지 않는다.

|원본|관련 정책|기존 기대|018 기대|보존할 목적|
|---|---|---|---|---|
|[test_dashboard.DashboardTests.test_open_ended_visits_preserve_normal_trip_metrics](../../../tests/test_dashboard.py#L61)|도시도 국가의 연도 근거|2013 국가 0, 2012 연간 기본 열|도시 81이 2013에 걸쳐 국가 1. 2012 유효 국가·도시 각 1 추가|일반 여행 지표 불변, 2012 여행·일수 0, 도시 평균 9|
|[test_dashboard.DashboardTests.test_multiple_open_ended_records_and_missing_dates](../../../tests/test_dashboard.py#L82)|국가별 서로 다른 여행과 도시 관측일|국가 재방문 0, 최초·연도 불명 국가 각 1|여행 70·71의 국가 2 중복 방문으로 재방문 국가 1. 날짜 없는 도시 31의 국가 3도 포함해 불명 국가 각 2|연도 후보 2019·2018, 도시 재방문 1/1, 숨김·평가·링크 보존|
|[test_dashboard.DashboardTests.test_overlap_affects_revisits_only](../../../tests/test_dashboard.py#L136)|미검토 중복은 차감 금지|겹치면 재방문 0, 일반 순위 2회|미검토 국가·도시 각 재방문 1, LIFE 순위 각 2회. 최초 쌍을 각각 중복 확정한 경우 공통 연도에서 각 0. 같은 날 반복은 한 사건, 다른 날 추가와 LIFE 단독 필터도 유지|원행·평가 각 2와 메모 유지, 확정 여부와 날짜 구별|
|[test_dashboard.DashboardTests.test_counts_ratings_and_status_independent](../../../tests/test_dashboard.py#L174)|대표 목적과 유효 사건 분리|상태 [1,2,2], 국가 재방문율 50%|TRIP·WORK·LIFE·PICK 각 1·1·1·2. 세 국가 중 일본만 재방문하여 1/3=33.3%|여행 5, 숨김 1, 9일, 일본 2회·평균 9와 평점·공백 유지|
|[test_dashboard.DashboardTests.test_year_boundary_and_first_ever](../../../tests/test_dashboard.py#L192)|선택 연도의 근거만 반영|2024 희망 0, 신규 국가 2|PICK 0, 나머지 각 1. 일본 두 여행과 벨기에·한국으로 유효 국가·도시 각 4|2024 여행 4, 시작 3, 7일, 신규 국가 2, 2025 여행 1|
|[test_dashboard.DashboardTests.test_domestic_and_wishlist](../../../tests/test_dashboard.py#L203)|희망은 실제 방문에서 제외|WANT 국가 2·도시 1|PICK 국가 2·도시 1, 여행 0·평균 없음. 국내 제외 시 WORK 1·PICK 2·LIFE 0|국내 제외 여행 4·국가 2, 목적지 불명 1|
|[test_dashboard.DashboardTests.test_continent_union_status_and_actual_visits](../../../tests/test_dashboard.py#L345)|전체 기간의 과거 상태 보완과 연간 실적 구분|유럽 전체 2/2, 연간 및 TRIP 각 1|수치는 유지. 전체는 벨기에 WORK 실적과 그리스 TRIP 보완, 2024는 벨기에만, TRIP은 그리스만|단순 개수 일치로 잘못된 국가 선택을 놓치지 않음|
|[test_dashboard.DashboardTests.test_read_queries_use_active_trips_and_no_link_fanout](../../../tests/test_dashboard.py#L426)|[조회 구성](../../../dashboard_018.py#L13)|SELECT 6개, 마지막 3개 삭제 조건, 마지막 링크 EXISTS|SELECT 8개, 검토 2종 포함. 여행 직접 삭제 제외 및 [목적 VIEW](../../../migrations/018_summary_views.sql) 경유 제외, 도시 질의에 EXISTS|읽기 전용·삭제 제외·링크 수에 따른 행 증식 방지|

### 10.3 여행·방문 9건

[여행 등록](../../../app.py#L2678) · [여행 수정](../../../app.py#L2770) · [부모 판정](../../../purpose_018.py#L140) · [표시 그룹](../../../app.py#L1673). 국가와 도시의 목적은 [입력 처리](../../../app.py#L1953) 후 **기본 쓰기와 별도 UPDATE**로 저장된다. 아래에서 목적 미지정 신규 행은 ∅이고 수정은 원래 값이 ∅인 자료를 사용한다. 부모 예시 11은 여행 7·국가 3과 일치하고 날짜를 포함하도록 준비한다.

|원본|관련 정책|기존 기대|018 기대|보존할 목적|
|---|---|---|---|---|
|[test_trips.TripRoutesTest.test_add_trip_calculates_stayed_day](../../../tests/test_trips.py#L73)|기본 여행 유형|6월 1~5일, 4,Y|동일 이름·메모·날짜, 4,Y,TRIP|체류일·목록 302·확정|
|[test_trips.TripRoutesTest.test_edit_trip_recalculates_stayed_day](../../../tests/test_trips.py#L137)|기존 유형 유지|7월 10~13일, 3,N,7|같은 수정값, 3,N,TRIP,7|체류일 재계산·비공개·대상·확정|
|[test_trip_countries.TripCountryRoutesTest.test_repeat_visits_group_by_dates_and_keep_unknown_cities_once](../../../tests/test_trip_countries.py#L135)|저장된 회차 우선|날짜로 40·42를 각각 배정, 41·43 보류|40·42에 각각 첫째·둘째 부모, 41·43에 ∅ 지정. 날짜 후보 판정도 별도 대조|4행 한 번씩, 1개국·3개 도시·9박 10일과 정렬|
|[test_trip_countries.TripCountryRoutesTest.test_modal_trip_edit_keeps_calendar_opt_out](../../../tests/test_trip_countries.py#L178)|유형과 공개 여부 분리|마지막 SQL 끝 N,7|여행 UPDATE 끝 N,TRIP,7. 이후 검토 조회와 구분|모달 saved=true와 확정|
|[test_trip_countries.TripCountryRoutesTest.test_detail_adds_country_and_calculates_stayed_day](../../../tests/test_trip_countries.py#L209)|[국가 신규](../../../app.py#L2129)|여행 7·국가 3, 6월 1~5일, 4|기존 INSERT 그대로, [후속 목적 UPDATE](../../../app.py#L2186)는 ∅,생성 ID|체류일·신규 대상·302·확정|
|[test_trip_countries.TripCountryRoutesTest.test_detail_edits_country_and_recalculates_stayed_day](../../../tests/test_trip_countries.py#L232)|국가 수정 대상 유지|국가 4, 7월 10~13일, 3,11,7|기본 UPDATE 유지, 후속 목적 ∅,11 및 자식 검토|여행·회차 범위와 체류일·복귀|
|[test_trip_countries.TripCountryRoutesTest.test_trip_locations_adds_location_for_trip_and_country](../../../tests/test_trip_countries.py#L335)|[도시 신규](../../../app.py#L2421)|7,3,21, 6월 1~3일, 2|기존 INSERT 유지, [후속 연결](../../../app.py#L2485)은 11,∅,생성 ID|국가·도시·체류일·경로·확정|
|[test_trip_countries.TripCountryRoutesTest.test_trip_locations_edits_location_for_trip_and_country](../../../tests/test_trip_countries.py#L370)|부모 생략 시 기존값|도시 22, 6월 2~4일, 2,31,7,3|날짜 비교 인자 포함 기존 UPDATE 유지, 후속 연결 11,∅,31|수정 범위·날짜·복귀·확정|
|[test_visit_delete.VisitDeletionTest.test_single_visit_owns_missing_and_out_of_range_dates](../../../tests/test_visit_delete.py#L115)|후보 판정과 저장 구분|날짜 미상·범위 밖 두 도시를 단일 회차에 자동 표시|유일 후보 10을 판정하고 연결한 두 행은 표시 2·보류 없음. ∅는 보류로 구별|국가 삭제 409·Seoul 오류와 행 보존|

### 10.4 실제 DB 4건

[요약 VIEW](../../../migrations/018_summary_views.sql#L54)와 [국가·도시 그룹](../../../app.py#L1673)을 기준으로 한다.

|원본|관련 정책|기존 기대|018 기대|보존할 목적|
|---|---|---|---|---|
|[test_visit_mysql.VisitMySQLTest.test_dashboard_open_ended_year_options](../../../tests/test_visit_mysql.py#L78)|유형과 관측 연도|9999 종료로 무기한 판정, 2017 선택|여행 2의 LIFE와 2017 방문으로 선택·안내 유지, 9999 후보 없음|기본 숨김에서 2017 없음·선택 초기화, 두 응답 200|
|[test_visit_mysql.VisitMySQLTest.test_travel_detail_filters](../../../tests/test_visit_mysql.py#L366)|대표 목적 우선|trip_id=1과 WANT에 국가 1|일반 여행 자료에서 TRIP에 국가 1, PICK에는 해당 국가 없음|도시·국가 교집합, 여행 삭제·옵션·요약 일치|
|[test_visit_mysql.VisitMySQLTest.test_live_counts_across_lists_details_and_search](../../../tests/test_visit_mysql.py#L704)|LIFE 파생 무제한|수동 Y 저장 후 해제 시 물리값 0|물리값 77 유지, LIFE면 표시 횟수 NULL·무제한, 일반 복원 후 2. 수동 저장은 과거 절|0→2→1→2, 목록·상세·검색과 삭제 복원|
|[test_visit_mysql.VisitMySQLTest.test_order_after_country_period_merge](../../../tests/test_visit_mysql.py#L1321)|보류 연결은 기간만으로 변경되지 않음|기간 수정으로 3,1,4,2,5 → 3,4,1,2,5|2·4가 ∅인 동안 원순서와 순위 유지, 부모 1로 명시 연결한 뒤 병합 순서 및 4,3,1,2 저장 확인|자동 병합은 과거 절, 현행은 재연결 전후 그룹·최종 순위와 5의 NULL 보존|

### 10.5 승인된 UI 문구 현행화 1건

|원본|근거|기존 기대|변경 기대|보존할 목적|
|---|---|---|---|---|
|[test_trips.TripModalTest.test_detail_links_to_edit_and_existing_itinerary_page](../../../tests/test_trips.py#L224)|018과 무관한 [기준 템플릿](../../../templates/trips/_detail.html#L15), 파일 변경 커밋 6da83ff|/trips/7의 방문 국가 관리|같은 링크의 여행 상세|5절 4항의 상세·수정·삭제·취소 검사를 모두 유지|

<a id="assertions"></a>

## 11. R3 — F 112건의 단언 보존과 혼합 검사

현행 109건과 이관 3건 모두 4절의 원본 ID를 변경 전 기준으로 삼는다. 단언은 실제 결과가 정해진 기대와 일치하는지 확인하는 코드다. 구현 시 원본 ID별로 입력·실패 지점·기존 단언 위치·대응 단언 위치·기대 응답·저장 전후 상태·검증 결과를 기록한다. 누락된 단언이 있으면 검토를 통과하지 못한다. F에서 업무 기대가 바뀌면 이식 작업을 멈추고 P 근거와 승인부터 갱신한다.

|검사 영역과 기존 사례|유지 조건|잘못된 통과를 막는 방법|
|---|---|---|
|오류 주입 — countries 14~15·21, locations 16~17, dashboard_browser 1|중복·잠금·일반 오류를 구별하고 입력 유지, 오류 전파나 503 및 복구를 원본대로 확인|의도한 SQL·함수까지 도달했고 예외가 실제 발생했는지 기록한다. 앞선 폼 거부나 다른 예외로 끝나면 실패다.|
|트랜잭션 — trip_countries 8·19~22, visit_delete 12|검증과 쓰기 순서, 성공 응답 전 확정, 실패 시 취소와 미확정 유지|SET과 대상 잠금을 구분한다. commit 자체가 실패하면 시도와 성공을 구분하고 별도 연결에서 전후 행을 비교한다.|
|경합 — visit_mysql 6·17·22·28~40|원본의 다른 연결, 선행·대기 순서, 응답·충돌 코드와 최종 행 수·값·부모·점수 유지|같은 임시 스키마에서 서로 다른 연결을 사용한다. 원래 동기화 지점에 도달했는지, 대기 해제와 작업 종료·예외 전달을 확인한다. 순차 호출·고정 지연·무조건 재시도로 대체하지 않는다.|
|이관 — visit_mysql 25·26·43|014·015 단계별 DDL, 인덱스·NULL 허용·점수·순서, 부분 실패·재개와 재적용 결과 유지|점수 준비만 직접 합성한다. 25의 점수 6과 실횟수 1, 26의 양쪽 점수 7 등 기존 조회를 제거하지 않는다.|
|모의 DB — trip_countries와 사전 폼|SQL별 대상·열·바인딩·횟수, 잠금 및 후속 호출, 반환 행 전체 확인|[FakeCursor](../../../tests/test_trip_countries.py#L8)는 결과 소진 시 None 또는 빈 배열을 반환한다. 예상 SQL 종류·테이블·조건과 인자에 맞는 응답만 소비하고 예상 밖 호출·남은 응답·누락 열은 실패로 처리한다.|

명시적으로 계획한 빈 결과만 허용한다. lastrowid는 해당 INSERT 후에만 제공하고 기존 ID와 다른 값으로 후속 UPDATE를 대조한다. SQL 공백 차이는 정규화하되 WHERE 범위, 자기 제외, FOR UPDATE, 순서 및 횟수는 생략하지 않는다. 모의 결과와 실제 DB 검사를 구분하고 기존 018_expand_mysql 9, visit_mysql 14~17·27~40 등에서 실제 제약과 최종 상태를 교차 확인한다. 새로운 집계·동시성 시나리오는 3단계 E·G 범위다.

### 분리할 원본과 하위 ID

아래는 구현 전 계획 ID다. 원본 전체 ID 뒤에 표의 접미사를 붙인 값이 추적 키다. unittest가 실제 수집하는 메서드 ID나 subTest 매개변수와의 대응을 구현 시 고정한다. 분리하지 않는 검사는 원본과 1:1이다.

|원본|필수 하위 ID 접미사와 책임|
|---|---|
|[test_visit_mysql.VisitMySQLTest.test_dashboard_read_only_016_schema](../../../tests/test_visit_mysql.py#L95)|#016 구형 조회 / #018 현행 읽기·평균·링크·숨김|
|[test_visit_mysql.VisitMySQLTest.test_live_counts_across_lists_details_and_search](../../../tests/test_visit_mysql.py#L704)|#manual 과거 수동 변경 / #live 현행 실시간 횟수 / #life 현행 무제한·복원|
|[test_visit_mysql.VisitMySQLTest.test_order_after_country_period_merge](../../../tests/test_visit_mysql.py#L1321)|#auto 과거 기간 병합 / #pending 현행 보류 / #linked 현행 연결·순위|
|[test_trip_urls.ExpandedURLs.test_all_types_and_review_mode](../../../tests/test_trip_urls.py#L383)|#active.TRIP·#active.WORK·#active.LIFE·#active.PICK 현행 / #review 이관 차단|
|[test_visit_delete.VisitDeletionTest.test_single_visit_owns_missing_and_out_of_range_dates](../../../tests/test_visit_delete.py#L115)|#unique 유일 후보 / #owned 명시 연결·삭제 거부 / #pending 미확정|
|[test_trip_countries.TripCountryRoutesTest.test_repeat_visits_group_by_dates_and_keep_unknown_cities_once](../../../tests/test_trip_countries.py#L135)|#candidate 날짜 후보 / #stored 저장된 귀속과 보류|
|[test_dashboard.DashboardTests.test_overlap_affects_revisits_only](../../../tests/test_dashboard.py#L136)|#open 미검토 / #confirmed 중복 확정 / #dates 같은 날·다른 날 및 필터|
|[test_018_expand_mysql.Test018ExpandMySQL.test_review_only_and_migrated_db_guard](../../../tests/test_018_expand_mysql.py#L177)|#legacyGuard 구 모드 접속 거부 / #reviewGate 검토·쓰기 제한과 전환 허용|

과거 원본 전체 실행이 필요한 경우 해당 결과를 과거 접미사에 연결한다. 현행과 이관의 하위 결과는 각각 따로 받는다. 예컨대 trip_urls 16의 네 유형은 유형별로 구분하고 review의 503 두 응답과 최종 8행까지 확인한다. 이관의 이전 버전 가드가 제거되는 경우 해당 절도 4단계 제거 전에 기준본에서 별도 보존·확인한다. 9절의 7개는 구형 5건과 혼합 2건의 재현 묶음이며 다른 이관 증빙을 대신하지 않는다.

단계별 필수 하위 ID 집합과 실제 완료 집합이 정확히 같고 각각 한 번씩 성공해야 원본이 충족된다. 하나라도 실패·오류·Skip·미실행·중복·시간 초과면 원본 미충족이다. 같은 원본의 여러 오류는 원본 실패 수로 한 번만 세고 상세 결과는 전부 남긴다. 4단계 이후 과거 절은 별도 이력 판정으로 옮기고 나머지 절의 의무는 유지한다.

<a id="browser"></a>

## 12. R5 — 실행기 실패 판정과 브라우저 원인

### 12.1 unittest와 독립 프로세스의 통합 판정

[현재 main](../../../tests/run_regression.py#L101)은 discover → countTestCases → TextTestRunner.run 순으로 실행한다. 현재 최소 260건, testsRun 일치, wasSuccessful(), skipped 비어 있음 검사는 유지 취지를 살리되 단계별 승인 ID 목록으로 보완한다.

1. 실행군별로 모듈을 가져오기 전에 환경을 고정한다. 수집 직후 실행 전 suite를 순회하고 loader.errors, 불러오기 실패, 중복 ID와 승인 목록 양방향 차집합을 검사한다. 실제 수집 결과에서 기대 목록을 매번 자동 생성하지 않는다. 분리 이후에는 9·11절의 대응표를 거쳐 원본까지 역검산한다.
2. unittest.TestResult의 startTest·stopTest와 addSuccess·addFailure·addError·addSkip·addSubTest를 기록한다. 성공한 하위 검사도 식별한다. 클래스 준비 실패·정리 실패, 예상 실패·예상 밖 성공도 별도 실패로 처리한다. 단순 반복문 안의 검사는 명시적 완료 지점을 정한다. 종료 이벤트만으로 성공을 가정하지 않는다.
3. 별도 필수 목록은 6절의 city-period, detail-close, calendar-filters, travel-filters 네 파일이다. 각각 준비·시작·화면별 완료·종료 상태와 소요 시간, 표준 오류를 남긴다. 기존 파일들의 출력 형식이 달라 공통 passed 문자열만 검사할 수 없다. 구현 시 모든 단언을 지난 뒤 내는 파일별 완료 신호와 예상 화면 집합을 정한다. city-period는 기본 화면 1회, 나머지는 각 3개 폭을 모두 요구한다.
4. 단언 실패, 시작 불가, 서버 준비 실패, Node·브라우저 오류, 제한 시간 초과, 강제 종료·비정상 반환, 결과 누락 또는 완료 신호 없는 0 종료 모두 실패다. 타임아웃은 자식 프로세스 트리 정리 후에도 실패로 남긴다. 다음 독립 작업의 성공으로 덮지 않는다. 실행 중단으로 결과가 없는 필수 항목도 실패다.
5. 최종 성공은 **모든 필수 원본과 하위 검사 충족 + 독립 4/4 + 모든 작업의 정상 종료와 정리**다. 어느 하나라도 어기면 부모 실행기도 0 이외 코드로 종료한다. 구현 검수 시 ID 하나 누락·중복, 하위 Skip, 스크립트 미시작·단언 실패·시간 초과·조기 0 종료를 각각 모의해 전체 실패로 전달되는지 점검한다.

### 12.2 018 진단의 브라우저 7건

이번 보완에서 기존 진단 로그와 [RatingBrowserTest](../../../tests/test_rating_browser.py), [DashboardBrowserTests](../../../tests/test_dashboard_browser.py)를 대조했다. 샌드박스 내부 시도는 Edge 기동 장애로 7건 모두 오류여서 제품 진단과 분리했다. 실제 Edge를 실행할 수 있는 환경에서 1단계 Python 3.12.14와 private_mysql의 임시 MySQL 9.7.0을 사용해 두 모듈만 다시 실행했다. 018 활성·검토 전용 해제, SplitResult 미사용 상태에서 메모리 안에서만 MySQL 오류를 기록한 뒤 다시 발생시켰다. **통과 1·실패 1·오류 5·Skip 0**으로 기존 진단과 일치했다. 독립 4개 스크립트의 결과는 이 수에 포함되지 않는다.

|4절 원본|브라우저 관찰|확인된 원인과 조치|
|---|---|---|
|rating_browser 1|관리 버튼 대기 10초 초과|1054 trip_type 누락. 활성 여행 자료와 국가 회차를 준비하고 버튼을 검사한다.|
|rating_browser 2|국가 2 평점 선택 대기 6초 초과|1054 trip_type 누락. 유형·부모·평가 가능 목적을 준비하고 저장·취소·위치를 유지한다.|
|rating_browser 3|탐색기 5행 대기 6초 초과|1054 vc.representative_status 누락. 018 요약 VIEW와 필터 자료를 준비하고 5행 및 정렬을 확인한다.|
|rating_browser 4|도시 1 클릭 대기 6초 초과|1054 trip_type 누락. seed_order 뒤 도시 자료까지 포함해 확장하고 메모·링크를 확인한다.|
|rating_browser 5|여행 링크 통과|[run_city_browser](../../../tests/test_rating_browser.py#L109)가 이 스크립트에만 expand_url_fixture를 적용한다. 중복 확장을 피한다.|
|rating_browser 6|순서 [1,3,2,4,6,5] 대신 빈 배열|1054 trip_type 누락. 회차·미확정·같은 날 자료와 초기 순서를 복원한다.|
|dashboard_browser 1|503 예상에 200|[dashboard_page](../../../app.py#L219)는 활성 로더를 선택하지만 [정상 자료](../../../tests/test_dashboard_browser.py#L46)와 [오류 주입](../../../tests/test_dashboard_browser.py#L63)은 구 로더를 패치한다. 두 곳 모두 dashboard_018.load_dashboard에 연결하고 호출·503·연도 유지·재로딩 복구를 검증한다.|

RatingBrowserTest의 5건은 Node의 비정상 종료가 Python에서 CalledProcessError로 집계됐다. 네 건의 화면 대기 초과와 한 건의 배열 불일치는 실행기 자체의 제한 시간 초과와 구별한다. 서버의 열 누락은 재현했으나 이를 해소한 뒤 UI가 모두 통과하는지는 아직 확인하지 않았다. 구현 후 서버 응답과 필수 필드·행 수부터 확인하고 7건과 별도 4종을 각각 재실행한다. 제한 시간 연장이나 기대 행 수 축소로 해결하지 않는다.
