# 020 2단계 자동화 테스트 전환 구현 및 자체 검증

[020 목차](../00-index.md) · [1단계 환경](01-environment.md) · [승인된 2-1 설계](02-test-transition-plan.md) · [원본별 대응](#mapping) · [검증 로그](#logs) · [후속 검토](#follow)

**2단계 최종 승인 완료** — 작업 브랜치는 `refactor/020-02-test-transition`이다. 1단계 완료 SHA는 `c41b8a09d2574fc1622bb286c2f3e5fe1cc7e499`, 독립 QA 기준 SHA는 `aa10b42a38cfdb827aabcbebf5b34c71a12d9091`이다.

Python 3.12.14와 3.14.5 각각 **원본 검증 목적 260개**를 보존했다. 추가 비교·분리 9회와 국가·도시 보존 검사 2건을 포함해 **회귀 271회**가 통과했다. **독립 Edge 4종**과 **실행기 자체 검사 5건**도 별도로 모두 통과했다. 실패·오류·Skip·누락은 모두 0건이다.

최종 판정은 [9절 독립 QA 보완 결과](#independent-qa)를 따른다. 1~8절의 269회는 최초 자체 검증 기록이다. [Q1·Q2](../16-debt.md#qa-defects)는 미해결 제품 결함이다. 결함 수정, main 병합, 3단계 착수는 별도 승인 대상이다.

## 1. 결과와 수량의 의미

두 환경 모두 기준 원본 260/260을 충족했고 전체 회귀 프로세스의 종료 코드는 각각 0이다. 아래 수량은 환경당 결과다. 실제 Edge 159.0.4402.78, Node.js 24.24.0, Node Playwright 1.62.1, 격리 MySQL 9.7.0을 사용했다.

|Python|현행|이관|과거|Edge|판정|
|---|---:|---:|---:|---:|---|
|3.12.14|235/235|22/22|12/12|4/4|실패·오류·Skip·누락 0|
|3.14.5|235/235|22/22|12/12|4/4|실패·오류·Skip·누락 0|

|실행군|기준 원본의 주 담당 수|추가 실행|실제 메서드 실행 수|
|---|---:|---:|---:|
|018 현행|234|016 읽기 전용 검사에서 이식한 018 검증 1|235|
|이관·검토|21|여행 링크 검토 전용 차단 1|22|
|고정 SHA 재현|5|혼합 2와 추가 비교 5|12|
|합계|260|9|269|

현행 소스에서 수집하는 메서드는 257개다. 기준본 260개 중 12개를 별도 실행한다. 두 버전에 공통인 7개가 있어 실행 횟수는 269, 서로 다른 메서드 이름은 262개다. 별도 Edge 스크립트 4종과 실행기 자체 검사 5건은 어느 숫자에도 합산하지 않는다. 모든 실행군과 필수 하위 검사가 성공한 경우에만 원본 260개를 충족한 것으로 처리한다.

## 2. 작업 순서와 중간 검증

|단계|변경·검증 내용|
|---|---|
|2-2|링크 /trips/7의 문구만 ‘여행 상세’로 현행화했다. 임시 기준본에 해당 테스트 파일만 덮어 기존 default 260/260(108.507초), 018-split 260/260(152.856초)을 확인했다.|
|2-3|사전 입력과 조회 행 분리, 명시적 여행 유형과 목적, 회차 키와 미확정 NULL, 018 통계 로더 및 검토 자료를 적용했다. 모의·화면·계산 127건을 중간 확인했다. 방문 삭제는 SQLite 대체에서 실제 격리 MySQL로 옮겼다. 014 복구 자료는 그 시점의 점수 행으로 준비한다.|
|2-4|격리 서버와 합성 자료를 구성해 독립 Edge 4종을 실행했다. city-period는 자체 폼으로 실행하고 나머지는 각자 다른 테스트 스키마에 대륙 1개·국가와 도시 각 4개·공개 여행 2개와 5월 방문을 만들었다. 각 화면 너비의 마지막 단언 뒤 EDGE_OK를 기록한다.|
|2-5|[실행기](../../../tests/run_regression.py)는 current, migration, history, edge를 독립 프로세스로 실행한다. LEGACY와 SplitResult를 제거했다. [고정 목록](../../../tests/regression_ids.json)과 실제 unittest ID 출현 횟수, 시작·종료·성공 목록, 혼합 시나리오, 자식 종료 코드 및 완료 신호를 대조한다.|
|2-6|1단계 가상환경 두 개에서 전체 회귀와 [오프라인 실패 주입 검사](../../../tests/check_regression_runner.py)를 실행했다. 중간 실패와 최종 판정을 구분했다.|

### 중간 실패와 조치

- 018의 SET TRANSACTION 문이 기존 첫 SQL 검사에 걸렸다. 테스트의 동기화 지점을 실제 여행 행 잠금으로 복원했다. 활성 자료에서는 부모 연결과 미확정 상태를 명시했다. 무제한 표시는 두 상세 템플릿의 ∞와 VIEW의 NULL을 함께 확인한다.
- 81건 중간 회차에서 기존 Edge 평점 검사 1건이 선택 상자 두 개를 구분하지 못했고, 대시보드 1건은 구형 안내를 찾았다. 평점은 대상 ID 필드만 지정했다. 대시보드는 실제 로더의 장애 주입·503·연도 유지 및 복구를 유지하고 안내 및 KPI를 현행화했다. 두 건 재실행 통과 후 전체 회귀에서 숨김 일반 여행과 LIFE 자료를 명시적으로 분리했다.
- 실행기 통합 중 Flask 모듈과 앱 인스턴스 혼동, 브라우저 목록의 사전 값을 개수로 해석한 문제가 있었다. 앱 설정과 스크립트 이름 목록을 직접 확인하도록 고쳤다. 이 중간 회차는 실패로 남기며 최종 통계에 합산하지 않는다.

## 3. 승인된 기대값 27건과 추가 확인 사항

[승인 근거 상세](02-test-transition-plan.md#expected)의 순번을 사용했다. 해당 27건은 모두 아래 대응표에 P로 표시한다.

|모듈·원본 순번|건수|기존 → 현행|
|---|---:|---|
|countries 9·11·12, locations 2·3|5|수동 상태·무제한 인자 → 희망·대륙·지도 열과 수동 필드 거부. 이름·대상 ID·저장 성공과 오류 시 쓰기 금지를 유지한다.|
|dashboard 1·2·5·8·9·10·21·27|8|도시 근거를 포함한 2013 국가 1, 미상 국가 2, 미확정과 확정 중복 구분, 국가 재방문 1/3, 2024 유효 국가·도시 각 4, PICK 분리, 유럽 실적과 보완 상태 구분, 6개에서 8개 조회로 전환했다.|
|trips 3·6, trip_countries 5·7·10·11·15·16, visit_delete 6|9|유형 바인딩, 공개 여부, 체류일, 기본 쓰기 뒤 생성·수정 ID로 목적과 부모를 저장하는 별도 UPDATE, 단일 후보와 저장된 귀속을 확인한다.|
|visit_mysql 1·8·18·42|4|LIFE 관측 연도, 대표 TRIP 검색, 물리 77과 0→2→1→2 분리, 회차 기간 변경 후 보류 유지 및 명시 재연결을 확인한다.|
|trips 9|1|기승인 UI 문구만 교체했다. 018 정책 변경과 구분한다.|

### 27건 외에 확인한 차이

아래는 제품의 현행 동작을 기록한 추가 비교다. 두 통계 동작은 최초 자체 검증 당시 정책으로 확정하지 않았다. 이전 기대도 고정 SHA에서 다시 실행한다. 원래 F·U 분류는 추적을 위해 그대로 표시한다.

|원본|실제 차이와 근거|보존 방법|
|---|---|---|
|dashboard 19|연도를 넘는 날짜 미상 방문 후 3월 재방문에서 2024 최초 불확실 국가·도시가 0/0 → 1/1이다. [선택 연도와 후보 범위](../../../dashboard_018.py#L247)가 다르다.|3월 여행만 고르면 0/0, 앞선 여행만 고르면 1/1, 새 방문은 0/0을 유지한다.|
|dashboard 24|국내 제외와 국가 2 필터를 함께 선택하면 목적지 미등록 안내가 0 → 1이다. [후보 전체](../../../dashboard_018.py#L315)에서 계산한다.|선택된 여행 수 1과 별도로 여행 2까지 한정하면 안내 0임을 검증한다.|
|dashboard_browser 1|[안내 문구](../../../templates/_dashboard_results.html#L98)가 바뀌고 1989년 도시만 있는 사례의 방문 국가가 0 → 1이다. 도시도 국가 증거가 된다.|국가·도시·여행·일수 1·1·0·0, 두 화면의 필터·상세·복구와 구형 KPI를 각각 검증한다.|
|countries 18|신규 폼의 TRIP 기본 선택 → 수동 상태 필드 없음과 희망 입력 존재.|중복 입력과 모달 보존에 더해 과거 기본 선택을 기준본에서 확인한다.|
|countries 12의 누락 조건|P 안의 예외다. 상태 미제출은 정상 입력이며 종전 유효값까지 직접 제출하면 거부한다. [master_018_values](../../../app.py#L96) 참조.|기존 누락 거부는 기준본에 보존한다. 현행 정상 폼은 추가·수정 성공 검사에서, 직접 제출은 양쪽 경로에서 무변경으로 확인한다.|

## 4. 검증 목적 보존과 DB 격리

- [모의 커서](../../../tests/test_trip_countries.py)는 응답 소진·잔여 결과·잘못된 기간 응답을 검사한다. 빈 결과는 명시한 조회 종류에만 허용한다. 신규 키 91과 기존 키 11·31을 구분해 후속 쓰기를 대조한다. 모의 커서는 실제 SQL 실행을 대체할 수 없으므로 실제 MySQL 경합 검사도 유지했다.
- [방문 삭제](../../../tests/test_visit_delete.py)는 1213·1451 오류를 쓰기 연결의 commit에 주입한다. commit 시도와 rollback 호출, 다른 연결에서 행 보존을 확인한다. [visit_mysql](../../../tests/test_visit_mysql.py)의 1205 대기 초과, 교착, 서로 다른 연결의 장벽, 잠금 해제 전 대기, 응답 및 최종 상태 단언을 유지했다.
- [독립 Edge](../../../tests/edge_suite.py)는 도시 기간 1280×720, 상세 닫기 1440·390·320×850, 달력·탐색 필터 각각 1280·375·320×850을 검증한다. 180초 제한, 화면별 완료 순서, 중복·누락 및 종료 상태를 검사한다.
- 그룹마다 dotenv를 끄고 합성 연결값을 먼저 설정했다. private_mysql이 새 데이터 디렉터리·루프백 동적 포트·격리 수준을 서버와 대조하고 PyMySQL의 외부 주소, 다른 포트 및 기본 3306 사용을 차단한다. 013은 네트워크를 끈 별도 Windows 파이프다. 개인 DB를 열어 비교하지 않았다. 미접속 판단은 실행 경로·격리 검사·로그에 근거하며 개인 서버의 감사 로그 조회는 하지 않았다.
- history는 git archive로 기준 SHA를 임시 복원해 당시 앱과 테스트 경로 및 ID 260개를 확인한 뒤 필요한 메서드만 실행한다. 현재 브랜치의 제품 코드로 구형 결과를 재현하지 않는다. 전체 실행에는 기준 Git 객체가 필요하다.

<a id="mapping"></a>

## 5. 전환 전후 대응표

[설계 4절](02-test-transition-plan.md#cases)의 원본 ID 순서다. 각 행의 실행군에서 같은 ID를 실행한다. H는 고정 SHA 전용이며 링크 대신 원본 ID를 표시한다. C는 현행, M은 이관이다. 추가 실행과 필수 하위 ID는 마지막 열에 표시한다. H에 덧붙인 비교는 원래 메서드 전체를 다시 실행한다.

|번호|원본 ID · 현행 위치|분류|실행군|추가 실행·하위 검사|
|---:|---|---|---|---|
|1|[test_018_expand_mysql.Test018ExpandMySQL.test_interrupted_prepare_and_review_lifecycle](../../../tests/test_018_expand_mysql.py#L43)|U|M|동일 ID|
|2|[test_018_expand_mysql.Test018ExpandMySQL.test_nullable_link_immutable_trip_country_and_rerun](../../../tests/test_018_expand_mysql.py#L94)|U|M|동일 ID|
|3|[test_018_expand_mysql.Test018ExpandMySQL.test_review_fk_cascade_and_same_destination](../../../tests/test_018_expand_mysql.py#L114)|U|M|동일 ID|
|4|[test_018_expand_mysql.Test018ExpandMySQL.test_data_backfill_views_and_life_reversion](../../../tests/test_018_expand_mysql.py#L127)|U|M|동일 ID|
|5|[test_018_expand_mysql.Test018ExpandMySQL.test_review_only_and_migrated_db_guard](../../../tests/test_018_expand_mysql.py#L177)|U|M|legacyGuard, reviewGate|
|6|[test_018_expand_mysql.Test018ExpandMySQL.test_legacy_unlimited_loss_is_explicit_block_or_ack](../../../tests/test_018_expand_mysql.py#L198)|U|M|동일 ID|
|7|[test_018_expand_mysql.Test018ExpandMySQL.test_m2_disjoint_date_edit_requires_reconsideration_and_rollback](../../../tests/test_018_expand_mysql.py#L212)|U|C|동일 ID|
|8|[test_018_expand_mysql.Test018ExpandMySQL.test_m3_trip_type_change_confirmation_and_retry](../../../tests/test_018_expand_mysql.py#L237)|U|C|동일 ID|
|9|[test_018_expand_mysql.Test018ExpandMySQL.test_018_crud_auto_parent_pick_and_rating](../../../tests/test_018_expand_mysql.py#L262)|U|C|동일 ID|
|10|[test_018_expand_mysql.Test018ExpandMySQL.test_l1_different_trips_check_periods_concurrently_018](../../../tests/test_018_expand_mysql.py#L298)|U|C|동일 ID|
|11|[test_018_expand_mysql.Test018ExpandMySQL.test_018_regression_memo_urls_order_calendar_and_pick_score](../../../tests/test_018_expand_mysql.py#L343)|U|C|동일 ID|
|12|[test_018_expand_mysql.Test018ExpandMySQL.test_h1_gate_blocks_open_and_undated_life_on_real_mysql](../../../tests/test_018_expand_mysql.py#L393)|U|M|동일 ID|
|13|[test_018_expand_mysql.Test018ExpandMySQL.test_l1_same_destination_concurrent_life_and_work_cannot_skip_review](../../../tests/test_018_expand_mysql.py#L403)|U|C|동일 ID|
|14|[test_018_expand_mysql.Test018ExpandMySQL.test_n2_confirmed_open_life_without_common_observed_year_is_noop](../../../tests/test_018_expand_mysql.py#L441)|U|M|동일 ID|
|1|[test_018_independent_review.ReviewCounterexamples.test_c1_nonoverlap_keeps_life_history_and_first_year](../../../tests/test_018_independent_review.py#L14)|U|C|동일 ID|
|2|[test_018_independent_review.ReviewCounterexamples.test_c1_one_confirmed_pair_does_not_suppress_other_year](../../../tests/test_018_independent_review.py#L29)|U|C|동일 ID|
|3|[test_018_independent_review.ReviewCounterexamples.test_h1_open_and_unknown_life_are_candidates_not_observed_years](../../../tests/test_018_independent_review.py#L39)|U|C|동일 ID|
|4|[test_018_independent_review.ReviewCounterexamples.test_open_life_confirmed_same_year_only_and_disjoint_same_year](../../../tests/test_018_independent_review.py#L51)|U|C|동일 ID|
|5|[test_018_independent_review.ReviewCounterexamples.test_h2_review_only_offline_mode_is_not_legacy_ui](../../../tests/test_018_independent_review.py#L66)|U|M|동일 ID|
|6|[test_018_independent_review.ReviewCounterexamples.test_r1_filtered_duplicate_representative_preserves_visible_visit](../../../tests/test_018_independent_review.py#L77)|U|C|동일 ID|
|7|[test_018_independent_review.ReviewCounterexamples.test_r2_country_city_year_evidence_is_identical_in_full_and_annual_scope](../../../tests/test_018_independent_review.py#L106)|U|C|동일 ID|
|8|[test_018_independent_review.ReviewCounterexamples.test_n1_one_life_country_with_multiyear_city_is_one_visit](../../../tests/test_018_independent_review.py#L144)|U|C|동일 ID|
|9|[test_018_independent_review.ReviewCounterexamples.test_n1_country_life_cities_and_mixed_purposes_dedup_by_trip](../../../tests/test_018_independent_review.py#L161)|U|C|동일 ID|
|1|[test_calendar.CalendarTests.test_life_record_is_excluded_from_calendar_only](../../../tests/test_calendar.py#L13)|F|C|동일 ID|
|2|[test_calendar.CalendarTests.test_visibility_ignores_names_and_visit_limits](../../../tests/test_calendar.py#L25)|F|C|동일 ID|
|3|[test_calendar.CalendarTests.test_new_year_and_multiple_years](../../../tests/test_calendar.py#L40)|F|C|동일 ID|
|4|[test_calendar.CalendarTests.test_leap_day_and_missing_dates](../../../tests/test_calendar.py#L48)|F|C|동일 ID|
|5|[test_calendar.CalendarTests.test_place_dates_are_not_inferred](../../../tests/test_calendar.py#L55)|F|C|동일 ID|
|6|[test_calendar.CalendarTests.test_calendar_filters_on_real_dates](../../../tests/test_calendar.py#L64)|F|C|동일 ID|
|7|[test_calendar.CalendarTests.test_panel_state_is_independent_of_calendar_filters](../../../tests/test_calendar.py#L79)|U|C|동일 ID|
|8|[test_calendar.CalendarTests.test_calendar_vary_full_and_partial](../../../tests/test_calendar.py#L93)|U|C|동일 ID|
|9|[test_calendar.CalendarTests.test_calendar_vary_merges_existing_values](../../../tests/test_calendar.py#L103)|U|C|동일 ID|
|10|[test_calendar.CalendarTests.test_route_and_validation](../../../tests/test_calendar.py#L110)|U|C|동일 ID|
|11|[test_calendar.CalendarTests.test_database_error_is_not_empty_calendar](../../../tests/test_calendar.py#L123)|U|C|동일 ID|
|1|[test_countries.CountryModalTest.test_list_opens_country_detail_and_keeps_search_and_sort](../../../tests/test_countries.py#L39)|U|C|동일 ID|
|2|[test_countries.CountryModalTest.test_detail_and_edit_fragments_link_back_to_each_other](../../../tests/test_countries.py#L57)|F|C|동일 ID|
|3|[test_countries.CountryModalTest.test_detail_lists_only_cities_belonging_to_country](../../../tests/test_countries.py#L81)|F|C|동일 ID|
|4|[test_countries.CountryModalTest.test_detail_searches_both_names_and_keeps_search_in_page_links](../../../tests/test_countries.py#L108)|U|C|동일 ID|
|5|[test_countries.CountryModalTest.test_detail_keeps_search_when_no_cities_match](../../../tests/test_countries.py#L129)|U|C|동일 ID|
|6|[test_countries.CountryModalTest.test_trips_tab_loads_active_trips_linked_to_country_and_keeps_city_state](../../../tests/test_countries.py#L139)|U|C|동일 ID|
|7|[test_countries.CountryModalTest.test_trips_tab_shows_empty_state](../../../tests/test_countries.py#L160)|U|C|동일 ID|
|8|[test_countries.CountryModalTest.test_country_opened_from_city_shows_basic_information_and_back](../../../tests/test_countries.py#L167)|U|C|동일 ID|
|9|[test_countries.CountryModalTest.test_modal_save_commits_and_redirects_to_updated_detail](../../../tests/test_countries.py#L183)|P|C|동일 ID|
|10|test_countries.CountryModalTest.test_unlimited_country_edit_preserves_null|L|H|동일 ID|
|11|[test_countries.CountryModalTest.test_invalid_unlimited_flag_does_not_write](../../../tests/test_countries.py#L199)|P|C|동일 ID|
|12|[test_countries.CountryModalTest.test_invalid_visit_status_rejected_on_add_and_edit](../../../tests/test_countries.py#L209)|P|C|H 원본 재현|
|13|test_countries.CountryModalTest.test_valid_visit_status_saved_on_add_and_edit|L|H|동일 ID|
|14|[test_countries.CountryModalTest.test_duplicate_keeps_modal_form_and_submitted_values](../../../tests/test_countries.py#L227)|F|C|동일 ID|
|15|[test_countries.CountryModalTest.test_duplicate_detected_by_database_rolls_back_modal_save](../../../tests/test_countries.py#L242)|F|C|동일 ID|
|16|[test_countries.CountryModalTest.test_direct_edit_still_returns_to_list_after_save](../../../tests/test_countries.py#L259)|F|C|동일 ID|
|17|[test_countries.CountryModalTest.test_missing_country_returns_not_found](../../../tests/test_countries.py#L271)|U|C|동일 ID|
|18|[test_countries.CountryModalTest.test_add_modal_loads_form_and_duplicate_keeps_entered_values](../../../tests/test_countries.py#L277)|F|C|H 원본 재현|
|19|[test_countries.CountryModalTest.test_modal_add_redirects_to_new_country_detail](../../../tests/test_countries.py#L300)|F|C|동일 ID|
|20|[test_countries.CountryModalTest.test_direct_add_still_returns_to_list_after_save](../../../tests/test_countries.py#L314)|F|C|동일 ID|
|21|[test_countries.CountryModalTest.test_country_add_wait_timeout_keeps_form_without_inserting](../../../tests/test_countries.py#L326)|F|C|동일 ID|
|22|[test_countries.CountryModalTest.test_check_name_uses_each_language_and_ignores_whitespace](../../../tests/test_countries.py#L335)|U|C|동일 ID|
|23|[test_countries.CountryModalTest.test_empty_name_check_skips_database](../../../tests/test_countries.py#L350)|U|C|동일 ID|
|24|[test_countries.CountryModalTest.test_edit_name_check_excludes_current_country](../../../tests/test_countries.py#L357)|U|C|동일 ID|
|1|[test_dashboard.DashboardTests.test_open_ended_visits_preserve_normal_trip_metrics](../../../tests/test_dashboard.py#L64)|P|C|동일 ID|
|2|[test_dashboard.DashboardTests.test_multiple_open_ended_records_and_missing_dates](../../../tests/test_dashboard.py#L85)|P|C|동일 ID|
|3|[test_dashboard.DashboardTests.test_unknown_open_visit_can_precede_known_arrival](../../../tests/test_dashboard.py#L112)|F|C|동일 ID|
|4|[test_dashboard.DashboardTests.test_open_end_only_is_not_an_exact_arrival](../../../tests/test_dashboard.py#L127)|F|C|동일 ID|
|5|[test_dashboard.DashboardTests.test_overlap_affects_revisits_only](../../../tests/test_dashboard.py#L139)|P|C|open, confirmed, dates|
|6|[test_dashboard.DashboardTests.test_sentinel_visit_dates_never_expand_years](../../../tests/test_dashboard.py#L176)|F|C|동일 ID|
|7|[test_dashboard.DashboardTests.test_error_keeps_requested_year](../../../tests/test_dashboard.py#L187)|U|C|동일 ID|
|8|[test_dashboard.DashboardTests.test_counts_ratings_and_status_independent](../../../tests/test_dashboard.py#L194)|P|C|동일 ID|
|9|[test_dashboard.DashboardTests.test_year_boundary_and_first_ever](../../../tests/test_dashboard.py#L212)|P|C|동일 ID|
|10|[test_dashboard.DashboardTests.test_domestic_and_wishlist](../../../tests/test_dashboard.py#L224)|P|C|동일 ID|
|11|[test_dashboard.DashboardTests.test_selected_city_and_trips_and_region](../../../tests/test_dashboard.py#L238)|F|C|동일 ID|
|12|[test_dashboard.DashboardTests.test_hidden_scope_is_explicit](../../../tests/test_dashboard.py#L248)|F|C|동일 ID|
|13|[test_dashboard.DashboardTests.test_sort_and_highlights_overlap](../../../tests/test_dashboard.py#L257)|F|C|동일 ID|
|14|[test_dashboard.DashboardTests.test_no_data_and_missing_dates](../../../tests/test_dashboard.py#L265)|F|C|동일 ID|
|15|[test_dashboard.DashboardTests.test_master_country_change_preserves_recorded_parent](../../../tests/test_dashboard.py#L272)|F|C|동일 ID|
|16|[test_dashboard.DashboardTests.test_route_validation_partial_error_and_escaping](../../../tests/test_dashboard.py#L282)|F|C|동일 ID|
|17|[test_dashboard.DashboardTests.test_first_visit_detailed_filter_same_year](../../../tests/test_dashboard.py#L305)|F|C|동일 ID|
|18|[test_dashboard.DashboardTests.test_missing_visit_dates_with_same_year_trip](../../../tests/test_dashboard.py#L320)|F|C|동일 ID|
|19|[test_dashboard.DashboardTests.test_ambiguous_cross_year_and_first_visit](../../../tests/test_dashboard.py#L335)|F|C|H 원본 재현|
|20|[test_dashboard.DashboardTests.test_uncertain_order_within_same_year](../../../tests/test_dashboard.py#L361)|F|C|동일 ID|
|21|[test_dashboard.DashboardTests.test_continent_union_status_and_actual_visits](../../../tests/test_dashboard.py#L371)|P|C|동일 ID|
|22|[test_dashboard.DashboardTests.test_gap_respects_departure_without_end_and_overlaps](../../../tests/test_dashboard.py#L385)|F|C|동일 ID|
|23|[test_dashboard.DashboardTests.test_gap_respects_return_without_start](../../../tests/test_dashboard.py#L397)|F|C|동일 ID|
|24|[test_dashboard.DashboardTests.test_domestic_only_vs_mixed_and_unknown](../../../tests/test_dashboard.py#L416)|F|C|H 원본 재현|
|25|[test_dashboard.DashboardTests.test_percentage_half_up](../../../tests/test_dashboard.py#L435)|U|C|동일 ID|
|26|[test_dashboard.DashboardTests.test_hidden_selection_notice_and_scope_sql](../../../tests/test_dashboard.py#L441)|F|C|동일 ID|
|27|[test_dashboard.DashboardTests.test_read_queries_use_active_trips_and_no_link_fanout](../../../tests/test_dashboard.py#L458)|P|C|동일 ID|
|1|[test_dashboard_018.Dashboard018Tests.test_country_filter_preserves_union_independent_of_city_status](../../../tests/test_dashboard_018.py#L30)|U|C|동일 ID|
|2|[test_dashboard_018.Dashboard018Tests.test_life_day_inside_ordinary_range_is_priority_not_a_decision](../../../tests/test_dashboard_018.py#L43)|U|C|동일 ID|
|3|[test_dashboard_018.Dashboard018Tests.test_ac01](../../../tests/test_dashboard_018.py#L51)|U|C|동일 ID|
|4|[test_dashboard_018.Dashboard018Tests.test_ac02](../../../tests/test_dashboard_018.py#L63)|U|C|동일 ID|
|5|[test_dashboard_018.Dashboard018Tests.test_ac03](../../../tests/test_dashboard_018.py#L69)|U|C|동일 ID|
|6|[test_dashboard_018.Dashboard018Tests.test_ac05_change_review](../../../tests/test_dashboard_018.py#L76)|U|C|동일 ID|
|7|[test_dashboard_018.Dashboard018Tests.test_country_union_mixed_and_pick](../../../tests/test_dashboard_018.py#L87)|U|C|동일 ID|
|8|[test_dashboard_018.Dashboard018Tests.test_sentinel_and_life_calendar](../../../tests/test_dashboard_018.py#L99)|U|C|동일 ID|
|1|[test_dashboard_018_http.Dashboard018HTTP.test_padded_sentinel_is_rejected_before_trip_write](../../../tests/test_dashboard_018_http.py#L10)|U|C|동일 ID|
|2|test_dashboard_018_http.Dashboard018HTTP.test_ac04_region_selection_distinguishes_db_error_from_nonexistent|L|H|동일 ID|
|3|[test_dashboard_018_http.Dashboard018HTTP.test_ac04_typed_dashboard_recovery](../../../tests/test_dashboard_018_http.py#L20)|U|C|동일 ID|
|1|[test_dashboard_browser.DashboardBrowserTests.test_desktop_and_mobile_filters](../../../tests/test_dashboard_browser.py#L17)|F|C|H 원본 재현|
|1|[test_locations.LocationRoutesTest.test_location_list_searches_both_names_and_displays_fallback_name](../../../tests/test_locations.py#L52)|U|C|동일 ID|
|2|[test_locations.LocationRoutesTest.test_add_location_saves_optional_korean_name](../../../tests/test_locations.py#L80)|P|C|동일 ID|
|3|[test_locations.LocationRoutesTest.test_edit_location_loads_and_updates_korean_name](../../../tests/test_locations.py#L102)|P|C|동일 ID|
|4|[test_locations.LocationModalTest.test_detail_and_edit_fragments_link_to_each_other](../../../tests/test_locations.py#L163)|F|C|동일 ID|
|5|[test_locations.LocationModalTest.test_city_detail_lists_trips_linked_to_that_city](../../../tests/test_locations.py#L186)|U|C|동일 ID|
|6|test_locations.LocationModalTest.test_unlimited_location_edit_and_release|L|H|동일 ID|
|7|[test_locations.LocationModalTest.test_modal_edit_returns_updated_detail](../../../tests/test_locations.py#L209)|F|C|동일 ID|
|8|[test_locations.LocationModalTest.test_city_opened_from_country_keeps_return_path_through_edit_and_save](../../../tests/test_locations.py#L220)|F|C|동일 ID|
|9|[test_locations.LocationModalTest.test_modal_add_returns_created_detail](../../../tests/test_locations.py#L248)|F|C|동일 ID|
|10|[test_locations.LocationModalTest.test_add_rejects_name_conflict_within_selected_country](../../../tests/test_locations.py#L267)|F|C|동일 ID|
|11|[test_locations.LocationModalTest.test_add_without_korean_name_checks_english_name_only](../../../tests/test_locations.py#L281)|F|C|동일 ID|
|12|[test_locations.LocationModalTest.test_check_name_uses_selected_country](../../../tests/test_locations.py#L290)|U|C|동일 ID|
|13|[test_locations.LocationModalTest.test_check_name_requires_a_country](../../../tests/test_locations.py#L305)|U|C|동일 ID|
|14|[test_locations.LocationModalTest.test_edit_checks_name_in_destination_country_and_excludes_current_city](../../../tests/test_locations.py#L312)|F|C|동일 ID|
|15|[test_locations.LocationModalTest.test_modal_add_and_edit_keep_values_when_country_does_not_exist](../../../tests/test_locations.py#L330)|F|C|동일 ID|
|16|[test_locations.LocationModalTest.test_database_duplicate_rolls_back_add_and_edit](../../../tests/test_locations.py#L344)|F|C|동일 ID|
|17|[test_locations.LocationModalTest.test_unrelated_integrity_error_is_not_reported_as_duplicate](../../../tests/test_locations.py#L378)|F|C|동일 ID|
|1|[test_purpose_018.Purpose018Tests.test_purpose_priority_and_pick](../../../tests/test_purpose_018.py#L20)|U|C|동일 ID|
|2|[test_purpose_018.Purpose018Tests.test_ac01_global_duplicate_before_year](../../../tests/test_purpose_018.py#L28)|U|C|동일 ID|
|3|[test_purpose_018.Purpose018Tests.test_ac02_clamp_known_date_before_deduplication](../../../tests/test_purpose_018.py#L38)|U|C|동일 ID|
|4|[test_purpose_018.Purpose018Tests.test_ac03_upper_bound_of_other_visit](../../../tests/test_purpose_018.py#L46)|U|C|동일 ID|
|5|[test_purpose_018.Purpose018Tests.test_ac05_candidates_never_auto_suppress](../../../tests/test_purpose_018.py#L53)|U|C|동일 ID|
|6|[test_purpose_018.Purpose018Tests.test_sentinel_not_a_year_and_no_name_mapping](../../../tests/test_purpose_018.py#L66)|U|C|동일 ID|
|7|[test_purpose_018.Purpose018Tests.test_parent_backfill_only_unique_within_same_trip_and_country](../../../tests/test_purpose_018.py#L74)|U|C|동일 ID|
|1|[test_rating_browser.RatingBrowserTest.test_admin_button_styles_in_edge](../../../tests/test_rating_browser.py#L19)|F|C|동일 ID|
|2|[test_rating_browser.RatingBrowserTest.test_rating_in_edge](../../../tests/test_rating_browser.py#L36)|F|C|동일 ID|
|3|[test_rating_browser.RatingBrowserTest.test_travel_sort_in_edge](../../../tests/test_rating_browser.py#L76)|F|C|동일 ID|
|4|[test_rating_browser.RatingBrowserTest.test_visit_details_in_edge](../../../tests/test_rating_browser.py#L100)|F|C|동일 ID|
|5|[test_rating_browser.RatingBrowserTest.test_trip_urls_in_edge](../../../tests/test_rating_browser.py#L103)|U|C|동일 ID|
|6|[test_rating_browser.RatingBrowserTest.test_city_order_in_edge](../../../tests/test_rating_browser.py#L106)|F|C|동일 ID|
|1|[test_region_validation.RegionValidationTest.test_invalid_region_formats_do_not_write](../../../tests/test_region_validation.py#L42)|F|C|동일 ID|
|2|[test_region_validation.RegionValidationTest.test_unknown_region_does_not_write](../../../tests/test_region_validation.py#L53)|F|C|동일 ID|
|3|[test_region_validation.RegionValidationTest.test_existing_region_is_saved_as_integer](../../../tests/test_region_validation.py#L63)|F|C|동일 ID|
|4|[test_region_validation.RegionValidationTest.test_missing_or_empty_region_is_saved_as_null](../../../tests/test_region_validation.py#L71)|F|C|동일 ID|
|1|[test_travel.TravelSearchRoutesTest.test_reject_invalid_detail_filters](../../../tests/test_travel.py#L45)|U|C|동일 ID|
|2|[test_travel.TravelSearchRoutesTest.test_travel_page_loads](../../../tests/test_travel.py#L51)|U|C|동일 ID|
|3|[test_travel.TravelSearchRoutesTest.test_travel_search_returns_unified_items](../../../tests/test_travel.py#L63)|U|C|동일 ID|
|4|[test_travel.TravelSearchRoutesTest.test_score_filters_bind_inclusive_bounds_and_combine](../../../tests/test_travel.py#L101)|U|C|동일 ID|
|5|[test_travel.TravelSearchRoutesTest.test_travel_sort_whitelist_and_directions](../../../tests/test_travel.py#L123)|U|C|동일 ID|
|6|[test_travel.TravelSearchRoutesTest.test_invalid_score_bounds_return_json_400_without_db](../../../tests/test_travel.py#L149)|U|C|동일 ID|
|7|[test_travel.TravelSearchRoutesTest.test_average_display_matches_existing_half_up_policy](../../../tests/test_travel.py#L159)|U|C|동일 ID|
|8|[test_travel.TravelSearchRoutesTest.test_search_connection_failure_returns_json_503](../../../tests/test_travel.py#L171)|U|C|동일 ID|
|9|[test_travel.TravelSearchRoutesTest.test_search_query_or_fetch_failure_closes_connection](../../../tests/test_travel.py#L179)|U|C|동일 ID|
|10|[test_travel.TravelSearchRoutesTest.test_search_empty_results_are_success](../../../tests/test_travel.py#L194)|U|C|동일 ID|
|1|[test_trip_countries.TripCountryRoutesTest.test_city_period_boundaries](../../../tests/test_trip_countries.py#L90)|U|C|동일 ID|
|2|[test_trip_countries.TripCountryRoutesTest.test_city_rejects_outside_explicit_or_automatic_visit](../../../tests/test_trip_countries.py#L101)|U|C|동일 ID|
|3|[test_trip_countries.TripCountryRoutesTest.test_country_cannot_exclude_child_date](../../../tests/test_trip_countries.py#L116)|U|C|동일 ID|
|4|[test_trip_countries.TripCountryRoutesTest.test_detail_shows_trip_and_joined_country_list](../../../tests/test_trip_countries.py#L142)|F|C|동일 ID|
|5|[test_trip_countries.TripCountryRoutesTest.test_repeat_visits_group_by_dates_and_keep_unknown_cities_once](../../../tests/test_trip_countries.py#L174)|P|C|candidate, stored|
|6|[test_trip_countries.TripCountryRoutesTest.test_modal_city_rejects_mismatched_country](../../../tests/test_trip_countries.py#L216)|U|C|동일 ID|
|7|[test_trip_countries.TripCountryRoutesTest.test_modal_trip_edit_keeps_calendar_opt_out](../../../tests/test_trip_countries.py#L226)|P|C|동일 ID|
|8|[test_trip_countries.TripCountryRoutesTest.test_modal_country_commits_before_success](../../../tests/test_trip_countries.py#L238)|F|C|동일 ID|
|9|[test_trip_countries.TripCountryRoutesTest.test_country_retry_retains_dates_and_selection](../../../tests/test_trip_countries.py#L246)|U|C|동일 ID|
|10|[test_trip_countries.TripCountryRoutesTest.test_detail_adds_country_and_calculates_stayed_day](../../../tests/test_trip_countries.py#L257)|P|C|동일 ID|
|11|[test_trip_countries.TripCountryRoutesTest.test_detail_edits_country_and_recalculates_stayed_day](../../../tests/test_trip_countries.py#L281)|P|C|동일 ID|
|12|[test_trip_countries.TripCountryRoutesTest.test_detail_rejects_reversed_country_dates](../../../tests/test_trip_countries.py#L312)|U|C|동일 ID|
|13|[test_trip_countries.TripCountryRoutesTest.test_independent_trip_country_menu_is_removed](../../../tests/test_trip_countries.py#L334)|U|C|동일 ID|
|14|[test_trip_countries.TripCountryRoutesTest.test_trip_locations_shows_country_locations_and_trip_location_list](../../../tests/test_trip_countries.py#L339)|F|C|동일 ID|
|15|[test_trip_countries.TripCountryRoutesTest.test_trip_locations_adds_location_for_trip_and_country](../../../tests/test_trip_countries.py#L385)|P|C|동일 ID|
|16|[test_trip_countries.TripCountryRoutesTest.test_trip_locations_edits_location_for_trip_and_country](../../../tests/test_trip_countries.py#L422)|P|C|동일 ID|
|17|[test_trip_countries.TripCountryRoutesTest.test_trip_locations_rejects_location_from_another_country](../../../tests/test_trip_countries.py#L461)|U|C|동일 ID|
|18|[test_trip_countries.TripCountryRoutesTest.test_visit_conflict_policy](../../../tests/test_trip_countries.py#L523)|U|C|동일 ID|
|19|[test_trip_countries.TripCountryRoutesTest.test_visit_add_and_edit_reject_duplicate_and_overlap](../../../tests/test_trip_countries.py#L550)|F|C|동일 ID|
|20|[test_trip_countries.TripCountryRoutesTest.test_visit_add_and_edit_allow_boundary_and_revisit](../../../tests/test_trip_countries.py#L564)|F|C|동일 ID|
|21|[test_trip_countries.TripCountryRoutesTest.test_visit_unknown_dates_allowed_and_invalid_dates_rejected](../../../tests/test_trip_countries.py#L585)|F|C|동일 ID|
|22|[test_trip_countries.TripCountryRoutesTest.test_visit_query_is_scoped_to_same_trip_and_target](../../../tests/test_trip_countries.py#L606)|F|C|동일 ID|
|23|[test_trip_countries.TimelineOrderTest.test_same_day_separates_visits_pending_and_warnings](../../../tests/test_trip_countries.py#L620)|F|C|동일 ID|
|1|[test_trip_urls.LinkValidation.test_boundaries_and_defaults](../../../tests/test_trip_urls.py#L49)|U|C|동일 ID|
|2|[test_trip_urls.LinkValidation.test_invalid_rows](../../../tests/test_trip_urls.py#L59)|U|C|동일 ID|
|3|[test_trip_urls.TripURLs.test_migration_and_missing_schema](../../../tests/test_trip_urls.py#L89)|U|M|동일 ID|
|4|[test_trip_urls.TripURLs.test_schema_matches_016](../../../tests/test_trip_urls.py#L107)|U|M|동일 ID|
|5|[test_trip_urls.TripURLs.test_diff_and_counts](../../../tests/test_trip_urls.py#L129)|F|C|동일 ID|
|6|[test_trip_urls.TripURLs.test_reject_malformed_and_foreign_ids](../../../tests/test_trip_urls.py#L167)|U|C|동일 ID|
|7|[test_trip_urls.TripURLs.test_multipart_urls_field_limit](../../../tests/test_trip_urls.py#L183)|U|C|동일 ID|
|8|[test_trip_urls.TripURLs.test_prior_snapshot_and_stale_edits](../../../tests/test_trip_urls.py#L200)|U|C|동일 ID|
|9|[test_trip_urls.TripURLs.test_parallel_saves](../../../tests/test_trip_urls.py#L223)|U|C|동일 ID|
|10|[test_trip_urls.TripURLs.test_empty_lists_read_before_parallel_inserts](../../../tests/test_trip_urls.py#L240)|U|C|동일 ID|
|11|[test_trip_urls.TripURLs.test_parallel_city_and_trip_links](../../../tests/test_trip_urls.py#L263)|U|C|동일 ID|
|12|[test_trip_urls.TripURLs.test_rollback_after_partial_write](../../../tests/test_trip_urls.py#L285)|U|C|동일 ID|
|13|[test_trip_urls.TripURLs.test_delete_wins_against_waiting_writer](../../../tests/test_trip_urls.py#L299)|U|C|동일 ID|
|14|[test_trip_urls.TripURLs.test_writer_wins_against_delete](../../../tests/test_trip_urls.py#L322)|U|C|동일 ID|
|15|[test_trip_urls.ExpandedURLs.test_deep_json_rejected_without_writes](../../../tests/test_trip_urls.py#L348)|U|C|동일 ID|
|16|[test_trip_urls.ExpandedURLs.test_all_types_and_review_mode](../../../tests/test_trip_urls.py#L383)|F|C|M [test_trip_urls.ExpandedURLs.test_review_only_links](../../../tests/test_trip_urls.py#L386) · 양쪽 각 2개 VIEW × 4유형|
|1|[test_trips.TripRoutesTest.test_visibility_validation](../../../tests/test_trips.py#L51)|U|C|동일 ID|
|2|[test_trips.TripRoutesTest.test_visibility_checkbox](../../../tests/test_trips.py#L64)|U|C|동일 ID|
|3|[test_trips.TripRoutesTest.test_add_trip_calculates_stayed_day](../../../tests/test_trips.py#L73)|P|C|동일 ID|
|4|[test_trips.TripRoutesTest.test_add_trip_rejects_reversed_dates](../../../tests/test_trips.py#L104)|U|C|동일 ID|
|5|[test_trips.TripRoutesTest.test_trip_list_filters_deleted_rows_and_overlapping_period](../../../tests/test_trips.py#L119)|U|C|동일 ID|
|6|[test_trips.TripRoutesTest.test_edit_trip_recalculates_stayed_day](../../../tests/test_trips.py#L137)|P|C|동일 ID|
|7|[test_trips.TripRoutesTest.test_delete_trip_is_soft_delete](../../../tests/test_trips.py#L176)|F|C|동일 ID|
|8|[test_trips.TripModalTest.test_list_opens_detail_without_action_column](../../../tests/test_trips.py#L209)|U|C|동일 ID|
|9|[test_trips.TripModalTest.test_detail_links_to_edit_and_existing_itinerary_page](../../../tests/test_trips.py#L224)|P|C|동일 ID|
|10|[test_trips.TripModalTest.test_trip_opened_from_country_returns_to_trips_tab_through_edit](../../../tests/test_trips.py#L244)|U|C|동일 ID|
|11|[test_trips.TripModalTest.test_trip_back_link_returns_directly_to_city_detail](../../../tests/test_trips.py#L270)|U|C|동일 ID|
|12|[test_trips.TripModalTest.test_modal_add_and_edit_redirect_to_saved_detail](../../../tests/test_trips.py#L282)|U|C|동일 ID|
|13|[test_trips.TripModalTest.test_modal_validation_keeps_entered_values](../../../tests/test_trips.py#L300)|U|C|동일 ID|
|14|[test_trips.TripModalTest.test_modal_delete_soft_deletes_and_returns_no_content](../../../tests/test_trips.py#L314)|F|C|동일 ID|
|1|[test_visit_count_views.VisitCountViewsTest.test_live_counts](../../../tests/test_visit_count_views.py#L105)|U|M|동일 ID|
|2|[test_visit_count_views.VisitCountViewsTest.test_counts_and_review](../../../tests/test_visit_count_views.py#L159)|U|M|동일 ID|
|3|[test_visit_count_views.CountOutputTest.test_incomplete_or_wrong_counts_fail_without_retry](../../../tests/test_visit_count_views.py#L202)|U|M|동일 ID|
|4|[test_visit_count_views.CountOutputTest.test_cli_requires_success_and_final_marker](../../../tests/test_visit_count_views.py#L217)|U|M|동일 ID|
|1|[test_visit_delete.VisitDeletionTest.test_rating_warning_data_is_per_visit](../../../tests/test_visit_delete.py#L71)|F|C|동일 ID|
|2|[test_visit_delete.VisitDeletionTest.test_city_delete_preserves_repeat_and_blocks_duplicate](../../../tests/test_visit_delete.py#L78)|F|C|동일 ID|
|3|[test_visit_delete.VisitDeletionTest.test_empty_visit_only_and_sequence](../../../tests/test_visit_delete.py#L88)|F|C|동일 ID|
|4|[test_visit_delete.VisitDeletionTest.test_children_block_country](../../../tests/test_visit_delete.py#L97)|F|C|동일 ID|
|5|[test_visit_delete.VisitDeletionTest.test_unassigned_city_blocks_empty_visit](../../../tests/test_visit_delete.py#L103)|F|C|동일 ID|
|6|[test_visit_delete.VisitDeletionTest.test_single_visit_owns_missing_and_out_of_range_dates](../../../tests/test_visit_delete.py#L111)|P|C|pending, unique, owned|
|7|[test_visit_delete.VisitDeletionTest.test_changed_master_country_warns_once_and_preserves_visit_ownership](../../../tests/test_visit_delete.py#L130)|F|C|동일 ID|
|8|[test_visit_delete.VisitDeletionTest.test_pending_mismatch_is_not_rendered_twice](../../../tests/test_visit_delete.py#L150)|F|C|동일 ID|
|9|[test_visit_delete.VisitDeletionTest.test_wrong_trip_invalid_and_deleted](../../../tests/test_visit_delete.py#L164)|F|C|동일 ID|
|10|[test_visit_delete.VisitDeletionTest.test_empty_states_and_masters](../../../tests/test_visit_delete.py#L174)|F|C|동일 ID|
|11|[test_visit_delete.VisitDeletionTest.test_reject_ambiguous_or_unconfirmed_request](../../../tests/test_visit_delete.py#L190)|U|C|동일 ID|
|12|[test_visit_delete.VisitDeletionTest.test_failed_commit_rolls_back](../../../tests/test_visit_delete.py#L197)|F|C|동일 ID|
|1|[test_visit_mysql.VisitMySQLTest.test_dashboard_open_ended_year_options](../../../tests/test_visit_mysql.py#L87)|P|C|동일 ID|
|2|test_visit_mysql.VisitMySQLTest.test_dashboard_read_only_016_schema|L|H|C [test_visit_mysql.VisitMySQLTest.test_dashboard_read_only_018_schema](../../../tests/test_visit_mysql.py#L104)|
|3|[test_visit_mysql.VisitMySQLTest.test_visit_details](../../../tests/test_visit_mysql.py#L142)|F|C|동일 ID|
|4|[test_visit_mysql.VisitMySQLTest.test_city_change_warnings_and_title_validation](../../../tests/test_visit_mysql.py#L217)|F|C|동일 ID|
|5|[test_visit_mysql.VisitMySQLTest.test_link_dates](../../../tests/test_visit_mysql.py#L261)|F|C|동일 ID|
|6|[test_visit_mysql.VisitMySQLTest.test_visit_details_race_and_rollback](../../../tests/test_visit_mysql.py#L321)|F|C|동일 ID|
|7|[test_visit_mysql.VisitMySQLTest.test_visit_details_migration](../../../tests/test_visit_mysql.py#L353)|U|M|동일 ID|
|8|[test_visit_mysql.VisitMySQLTest.test_travel_detail_filters](../../../tests/test_visit_mysql.py#L375)|P|C|동일 ID|
|9|[test_visit_mysql.VisitMySQLTest.test_calendar_detail_filters](../../../tests/test_visit_mysql.py#L407)|F|C|동일 ID|
|10|[test_visit_mysql.VisitMySQLTest.test_calendar_uses_country_recorded_on_city_visit](../../../tests/test_visit_mysql.py#L454)|F|C|동일 ID|
|11|[test_visit_mysql.VisitMySQLTest.test_calendar_migration_and_rollback](../../../tests/test_visit_mysql.py#L469)|U|M|동일 ID|
|12|[test_visit_mysql.VisitMySQLTest.test_personal_calendar_transfer](../../../tests/test_visit_mysql.py#L498)|U|M|동일 ID|
|13|[test_visit_mysql.VisitMySQLTest.test_calendar_visibility_round_trip](../../../tests/test_visit_mysql.py#L521)|F|C|동일 ID|
|14|[test_visit_mysql.VisitMySQLTest.test_delete_only_empty_repeat](../../../tests/test_visit_mysql.py#L623)|F|C|동일 ID|
|15|[test_visit_mysql.VisitMySQLTest.test_pending_city_blocks_both_repeats](../../../tests/test_visit_mysql.py#L635)|F|C|동일 ID|
|16|[test_visit_mysql.VisitMySQLTest.test_rating_lifecycle](../../../tests/test_visit_mysql.py#L653)|F|C|동일 ID|
|17|[test_visit_mysql.VisitMySQLTest.test_score_lock_timeout_and_deadlock](../../../tests/test_visit_mysql.py#L696)|F|C|동일 ID|
|18|[test_visit_mysql.VisitMySQLTest.test_live_counts_across_lists_details_and_search](../../../tests/test_visit_mysql.py#L746)|P|C|live, life, H 원본 재현|
|19|[test_visit_mysql.VisitMySQLTest.test_count_sort_ignores_reversed_legacy_order](../../../tests/test_visit_mysql.py#L794)|F|C|동일 ID|
|20|[test_visit_mysql.VisitMySQLTest.test_score_half_up_and_distinct_trips](../../../tests/test_visit_mysql.py#L809)|F|C|동일 ID|
|21|[test_visit_mysql.VisitMySQLTest.test_travel_search_score_bounds_and_soft_delete](../../../tests/test_visit_mysql.py#L822)|F|C|동일 ID|
|22|[test_visit_mysql.VisitMySQLTest.test_score_race](../../../tests/test_visit_mysql.py#L865)|F|C|동일 ID|
|23|[test_visit_mysql.VisitMySQLTest.test_score_sort_before_rounding](../../../tests/test_visit_mysql.py#L879)|F|C|동일 ID|
|24|[test_visit_mysql.VisitMySQLTest.test_score_target_change_and_sort](../../../tests/test_visit_mysql.py#L907)|F|C|동일 ID|
|25|[test_visit_mysql.VisitMySQLTest.test_score_migration_rollback](../../../tests/test_visit_mysql.py#L956)|F|M|동일 ID|
|26|[test_visit_mysql.VisitMySQLTest.test_score_partial_ddl_recovery](../../../tests/test_visit_mysql.py#L1004)|F|M|동일 ID|
|27|[test_visit_mysql.VisitMySQLTest.test_score_cascade](../../../tests/test_visit_mysql.py#L1061)|F|C|동일 ID|
|28|[test_visit_mysql.VisitMySQLTest.test_country_delete_serializes_city_add](../../../tests/test_visit_mysql.py#L1107)|F|C|동일 ID|
|29|[test_visit_mysql.VisitMySQLTest.test_city_add_serializes_country_delete](../../../tests/test_visit_mysql.py#L1110)|F|C|동일 ID|
|30|[test_visit_mysql.VisitMySQLTest.test_different_trips_can_save_countries_concurrently](../../../tests/test_visit_mysql.py#L1139)|F|C|동일 ID|
|31|[test_visit_mysql.VisitMySQLTest.test_different_trips_can_save_cities_concurrently](../../../tests/test_visit_mysql.py#L1142)|F|C|동일 ID|
|32|[test_visit_mysql.VisitMySQLTest.test_different_trips_can_edit_countries_concurrently](../../../tests/test_visit_mysql.py#L1145)|F|C|동일 ID|
|33|[test_visit_mysql.VisitMySQLTest.test_different_trips_can_edit_cities_concurrently](../../../tests/test_visit_mysql.py#L1148)|F|C|동일 ID|
|34|[test_visit_mysql.VisitMySQLTest.test_edit_excludes_its_own_period](../../../tests/test_visit_mysql.py#L1151)|F|C|동일 ID|
|35|[test_visit_mysql.VisitMySQLTest.test_edit_rejects_overlap_with_another_visit](../../../tests/test_visit_mysql.py#L1162)|F|C|동일 ID|
|36|[test_visit_mysql.VisitMySQLTest.test_same_trip_rejects_simultaneous_duplicate](../../../tests/test_visit_mysql.py#L1214)|F|C|동일 ID|
|37|[test_visit_mysql.VisitMySQLTest.test_same_trip_rejects_simultaneous_overlap](../../../tests/test_visit_mysql.py#L1218)|F|C|동일 ID|
|38|[test_visit_mysql.VisitMySQLTest.test_parent_lock_timeout_rolls_back_and_preserves_add_input](../../../tests/test_visit_mysql.py#L1222)|F|C|동일 ID|
|39|[test_visit_mysql.VisitMySQLTest.test_edit_lock_timeout_rolls_back_and_preserves_input](../../../tests/test_visit_mysql.py#L1244)|F|C|동일 ID|
|40|[test_visit_mysql.VisitMySQLTest.test_edit_deadlock_rolls_back_and_preserves_input](../../../tests/test_visit_mysql.py#L1271)|F|C|동일 ID|
|41|[test_visit_mysql.VisitMySQLTest.test_null_dates_render_as_empty_inputs_and_missing_dates](../../../tests/test_visit_mysql.py#L1315)|F|C|동일 ID|
|42|[test_visit_mysql.VisitMySQLTest.test_order_after_country_period_merge](../../../tests/test_visit_mysql.py#L1370)|P|C|pending, linked, H 원본 재현|
|43|[test_visit_mysql.VisitMySQLTest.test_order_rollback_after_save](../../../tests/test_visit_mysql.py#L1395)|F|M|동일 ID|
|44|[test_visit_mysql.VisitMySQLTest.test_order_on_country_locations_page](../../../tests/test_visit_mysql.py#L1413)|F|C|동일 ID|
|45|[test_visit_mysql.VisitMySQLTest.test_order_excludes_same_day_country_mismatch](../../../tests/test_visit_mysql.py#L1421)|F|C|동일 ID|
|46|[test_visit_mysql.VisitMySQLTest.test_city_order](../../../tests/test_visit_mysql.py#L1438)|F|C|동일 ID|
|1|[test_world_map.WorldMapAssetTests.test_unique_exact_keys_and_geometry](../../../tests/test_world_map.py#L21)|U|C|동일 ID|
|2|[test_world_map.WorldMapAssetTests.test_independent_regions_and_microstates](../../../tests/test_world_map.py#L31)|U|C|동일 ID|
|3|[test_world_map.WorldMapAssetTests.test_csv_matches_json_for_manual_entry](../../../tests/test_world_map.py#L39)|U|C|동일 ID|
|4|[test_world_map.WorldMapAssetTests.test_echarts_render_offline_and_marker_colors](../../../tests/test_world_map.py#L47)|U|C|동일 ID|

<a id="logs"></a>

## 6. 실행 방법과 로그

[1단계 준비 절차](01-environment.md)에 따라 격리 환경을 선택하고 Node 모듈 경로와 Edge 실행 파일을 설정한 뒤 저장소 루트에서 두 환경 각각 실행한다. 기존 default·018-split 명령은 기준본에서만 사용한다.

```powershell
python -V
python -B -u -X utf8 tests/run_regression.py --mode 018-full
python -B -X utf8 tests/check_regression_runner.py
```

그룹 단독 진단 시 --mode 값은 current, migration, history, edge 중 하나다. 단독 성공만으로 전체 성공을 판정하지 않는다. 실패 전파 자체 검사는 두 환경에서 각 5/5 통과했다. 실제 unittest 이벤트와 가짜 자식 프로세스로 누락·중복·대체 ID, Skip·하위 Skip·실패·예외·하위 누락, 화면 누락·중복, 시작 오류·시간 초과·비정상 종료 및 완료 신호 없는 0 종료를 확인했다.

다음은 최종 실행 로그에서 버전·격리·수집·통과·시간·완료 행을 발췌한 것이다. 로컬 경로, 임시 포트, HTTP 요청과 의도적인 장애 주입의 긴 예외 내용은 제외했다. 실행 시간은 unittest 자체 시간이며 서버 준비·별도 스크립트 시간은 포함하지 않는다.

### Python 3.12.14

```text
Python 3.12.14 (main, Aug 25 2026, 14:01:42) [MSC v.1944 64 bit (AMD64)]
v24.24.0 1.62.1
Verified private MySQL 9.7.0, REPEATABLE-READ
COLLECT current inventory=257 selected=235 mode=True
Admin button styles passed in 159.0.4402.78
Ran 235 tests in 149.326s
OK
SCENARIOS test_dashboard.DashboardTests.test_overlap_affects_revisits_only open confirmed dates
SCENARIOS test_trip_countries.TripCountryRoutesTest.test_repeat_visits_group_by_dates_and_keep_unknown_cities_once candidate stored
SCENARIOS test_trip_urls.ExpandedURLs.test_all_types_and_review_mode trip_country_purpose_view/LIFE trip_country_purpose_view/WORK trip_country_purpose_view/TRIP trip_country_purpose_view/PICK trip_location_purpose_view/LIFE trip_location_purpose_view/WORK trip_location_purpose_view/TRIP trip_location_purpose_view/PICK
SCENARIOS test_visit_delete.VisitDeletionTest.test_single_visit_owns_missing_and_out_of_range_dates pending unique owned
SCENARIOS test_visit_mysql.VisitMySQLTest.test_live_counts_across_lists_details_and_search live life
SCENARIOS test_visit_mysql.VisitMySQLTest.test_order_after_country_period_merge pending linked
COMPLETE current
Verified private MySQL 9.7.0, REPEATABLE-READ
COLLECT migration inventory=257 selected=22 mode=True
Ran 22 tests in 45.316s
OK
SCENARIOS test_018_expand_mysql.Test018ExpandMySQL.test_review_only_and_migrated_db_guard legacyGuard reviewGate
SCENARIOS test_trip_urls.ExpandedURLs.test_review_only_links trip_country_purpose_view/LIFE trip_country_purpose_view/WORK trip_country_purpose_view/TRIP trip_country_purpose_view/PICK trip_location_purpose_view/LIFE trip_location_purpose_view/WORK trip_location_purpose_view/TRIP trip_location_purpose_view/PICK
COMPLETE migration
BASE c41b8a09d2574fc1622bb286c2f3e5fe1cc7e499 archive sha256 12ecbf836a1d1b8d96d8e9bff78a72714e6a1c14f88536f77e280e07affe48f2
Verified private MySQL 9.7.0, REPEATABLE-READ
COLLECT history inventory=260 selected=12 mode=False
Ran 12 tests in 24.046s
OK
COMPLETE history
Verified private MySQL 9.7.0, REPEATABLE-READ
EDGE_OK 1280
EDGE PASS city-period
EDGE_OK 1440
EDGE_OK 390
EDGE_OK 320
EDGE PASS detail-close
EDGE_OK 1280
EDGE_OK 375
EDGE_OK 320
EDGE PASS calendar-filters
EDGE_OK 1280
EDGE_OK 375
EDGE_OK 320
EDGE PASS travel-filters
COMPLETE edge
PASS originals=260 edge=4 skipped=0 missing=0
```

### Python 3.14.5

```text
Python 3.14.5 (tags/v3.14.5:5607950, May 10 2026, 10:43:50) [MSC v.1944 64 bit (AMD64)]
v24.24.0 1.62.1
Verified private MySQL 9.7.0, REPEATABLE-READ
COLLECT current inventory=257 selected=235 mode=True
Admin button styles passed in 159.0.4402.78
Ran 235 tests in 232.234s
OK
SCENARIOS test_dashboard.DashboardTests.test_overlap_affects_revisits_only open confirmed dates
SCENARIOS test_trip_countries.TripCountryRoutesTest.test_repeat_visits_group_by_dates_and_keep_unknown_cities_once candidate stored
SCENARIOS test_trip_urls.ExpandedURLs.test_all_types_and_review_mode trip_country_purpose_view/LIFE trip_country_purpose_view/WORK trip_country_purpose_view/TRIP trip_country_purpose_view/PICK trip_location_purpose_view/LIFE trip_location_purpose_view/WORK trip_location_purpose_view/TRIP trip_location_purpose_view/PICK
SCENARIOS test_visit_delete.VisitDeletionTest.test_single_visit_owns_missing_and_out_of_range_dates pending unique owned
SCENARIOS test_visit_mysql.VisitMySQLTest.test_live_counts_across_lists_details_and_search live life
SCENARIOS test_visit_mysql.VisitMySQLTest.test_order_after_country_period_merge pending linked
COMPLETE current
Verified private MySQL 9.7.0, REPEATABLE-READ
COLLECT migration inventory=257 selected=22 mode=True
Ran 22 tests in 37.184s
OK
SCENARIOS test_018_expand_mysql.Test018ExpandMySQL.test_review_only_and_migrated_db_guard legacyGuard reviewGate
SCENARIOS test_trip_urls.ExpandedURLs.test_review_only_links trip_country_purpose_view/LIFE trip_country_purpose_view/WORK trip_country_purpose_view/TRIP trip_country_purpose_view/PICK trip_location_purpose_view/LIFE trip_location_purpose_view/WORK trip_location_purpose_view/TRIP trip_location_purpose_view/PICK
COMPLETE migration
BASE c41b8a09d2574fc1622bb286c2f3e5fe1cc7e499 archive sha256 12ecbf836a1d1b8d96d8e9bff78a72714e6a1c14f88536f77e280e07affe48f2
Verified private MySQL 9.7.0, REPEATABLE-READ
COLLECT history inventory=260 selected=12 mode=False
Ran 12 tests in 11.306s
OK
COMPLETE history
Verified private MySQL 9.7.0, REPEATABLE-READ
EDGE_OK 1280
EDGE PASS city-period
EDGE_OK 1440
EDGE_OK 390
EDGE_OK 320
EDGE PASS detail-close
EDGE_OK 1280
EDGE_OK 375
EDGE_OK 320
EDGE PASS calendar-filters
EDGE_OK 1280
EDGE_OK 375
EDGE_OK 320
EDGE PASS travel-filters
COMPLETE edge
PASS originals=260 edge=4 skipped=0 missing=0
```

## 7. 변경 파일

README와 실행 가이드는 현재 명령으로 연결하고 사전 명세에는 이력 표시를 추가했다. 설계 보고서는 기존 미추적 문서를 내용 변경 없이 포함했다. 아래는 이번 작업의 제출 대상 29개다.

- [README.md](../../../README.md)
- [docs/020/00-index.md](../../../docs/020/00-index.md)
- [docs/020/06-testing.md](../../../docs/020/06-testing.md)
- [docs/020/15-tests.md](../../../docs/020/15-tests.md)
- [docs/020/reports/02-test-transition-plan.md](../../../docs/020/reports/02-test-transition-plan.md)
- [docs/020/reports/02-test-transition.md](../../../docs/020/reports/02-test-transition.md)
- [tests/calendar-filters-edge.cjs](../../../tests/calendar-filters-edge.cjs)
- [tests/check_regression_runner.py](../../../tests/check_regression_runner.py)
- [tests/city-period-edge.cjs](../../../tests/city-period-edge.cjs)
- [tests/detail-close-edge.cjs](../../../tests/detail-close-edge.cjs)
- [tests/edge_suite.py](../../../tests/edge_suite.py)
- [tests/rating-edge.cjs](../../../tests/rating-edge.cjs)
- [tests/regression_ids.json](../../../tests/regression_ids.json)
- [tests/run_regression.py](../../../tests/run_regression.py)
- [tests/test_018_expand_mysql.py](../../../tests/test_018_expand_mysql.py)
- [tests/test_calendar.py](../../../tests/test_calendar.py)
- [tests/test_countries.py](../../../tests/test_countries.py)
- [tests/test_dashboard.py](../../../tests/test_dashboard.py)
- [tests/test_dashboard_018_http.py](../../../tests/test_dashboard_018_http.py)
- [tests/test_dashboard_browser.py](../../../tests/test_dashboard_browser.py)
- [tests/test_locations.py](../../../tests/test_locations.py)
- [tests/test_rating_browser.py](../../../tests/test_rating_browser.py)
- [tests/test_region_validation.py](../../../tests/test_region_validation.py)
- [tests/test_trip_countries.py](../../../tests/test_trip_countries.py)
- [tests/test_trip_urls.py](../../../tests/test_trip_urls.py)
- [tests/test_trips.py](../../../tests/test_trips.py)
- [tests/test_visit_delete.py](../../../tests/test_visit_delete.py)
- [tests/test_visit_mysql.py](../../../tests/test_visit_mysql.py)
- [tests/travel-filters-edge.cjs](../../../tests/travel-filters-edge.cjs)

<a id="follow"></a>

## 8. 독립 QA와 후속 단계

1. dashboard 19·24는 현행 수치와 사용자에게 보여야 할 의미가 같은지 별도 검토한다. 특히 선택 국가에 속하지 않는 여행의 미등록 안내는 당시 제품 결함 후보로 남겼고 독립 QA에서 결함으로 확인했다. 제품 수정은 하지 않았다.
2. 클로 QA에서는 위 두 사례, 명시 부모와 미확정 회차의 차이, 오류 후 독립 연결 조회, 스크립트 실패 전파를 우선 확인한다. 3단계 E·G 신규 집계·동시성 시나리오는 이번 실행 횟수에 포함하지 않았다.
3. 4단계에서 호환 코드 제거 전에 고정 SHA 재현 및 Git 객체 보존을 확인한다. 제거 이후 과거 이력은 별도 실행으로 분리한다. 이번에는 제품의 017 호환 코드를 유지했다.
4. 제품 소스·DB 정의·개인 DB 변경, 커밋·푸시·병합은 수행하지 않았다. 기존 진단 자료와 이전 공유 ZIP은 변경하지 않았다.

<a id="independent-qa"></a>

## 9. 독립 QA 보완 결과

기준 커밋 [aa10b42a38cfdb827aabcbebf5b34c71a12d9091](https://github.com/acholyte1/TravelProject/commit/aa10b42a38cfdb827aabcbebf5b34c71a12d9091) · 브랜치 `refactor/020-02-test-transition`. 앞 절은 이 커밋의 최초 자체 검증 이력이다. 두 Python 환경에서 전체 회귀 종료 코드 0을 확인했다. 아래 결과가 독립 QA 이후의 판정이다. 과거 재현용 소스는 계속 1단계 완료 커밋 `c41b8a09d2574fc1622bb286c2f3e5fe1cc7e499`에서 가져온다.

### 9.1 Q1·Q2는 알려진 제품 결함

두 건 모두 미수정 상태다. [대시보드 검사](../../../tests/test_dashboard.py)의 `subTest(known_defect=...)`는 현재 결함이 재현되는지 확인한다. 이 검사가 통과해도 정상 정책을 충족한 것으로 판정하지 않는다. 결함이 수정되면 해당 재현 단언을 정상값으로 변경하고 결함 표식을 해제해야 한다. 구형 SHA 재현은 이전 기대의 증거로 유지한다.

|결함·원본|재현 조건|정상 정책|현행 결과와 영향|후속 수정 및 확인|
|---|---|---|---|---|
|Q1 · dashboard 19 · test_ambiguous_cross_year_and_first_visit|2023-12-28~2024-01-04 여행의 방문일은 미상이다. 같은 국가·도시를 2024-03-01~04 다시 방문하고 2024년을 선택한다.|보이는 3월 방문은 최초 후보가 아니다. 최초 불확실 국가·도시 각 0, 신규 방문 각 0이다.|최초 불확실 안내가 각 1로 과대 표시된다. 신규 방문 각 0은 유지된다.|[선택 자료와 후보 비교](../../../dashboard_018.py#L247)에서 선택 연도 범위와 전체 이력의 역할을 분리한다. 3월 여행 단독 0/0, 앞선 여행 단독 1/1, 전체 1/1도 유지한다.|
|Q2 · dashboard 24 · test_domestic_only_vs_mixed_and_unknown|방문지 없는 여행 3과 국내 전용 여행 1, 국내외 혼합 여행 2를 둔다. 국내 제외 후 국가 2를 선택한다.|혼합 여행만 1건, 목적지 미등록 안내 0건이다.|여행 수는 1이지만 제외한 여행 3까지 미등록 안내에 남아 1건으로 표시된다.|[후보 구성](../../../dashboard_018.py#L215)과 [안내 집계](../../../dashboard_018.py#L315)의 범위를 맞춘다. 국내 제외만 적용 시 미등록 1, 여행 2까지 한정 시 0이라는 별도 정상 단언을 유지한다.|

### 9.2 원본·추가 검사와 결함 주입

- **국가·도시 수정** — [VisitMySQLTest](../../../tests/test_visit_mysql.py)의 `test_country_edit_preserves_unlimited`와 `test_location_edit_preserves_unlimited` 두 메서드를 현행군에 추가했다. 각각 Y/NULL, N/77 두 경우를 준비하고 이름과 희망 여부만 바꿔 POST한다. 302 뒤 새 연결에서 변경된 이름·희망 Y와 기존 물리 열 두 개를 함께 대조한다. [국가 수정](../../../app.py#L940)과 [도시 수정](../../../app.py#L1427) 경로가 실제로 저장해야만 통과한다. 파생 VIEW 값만으로 판정하지 않는다.
- **덮어쓰기 주입** — 원 QA의 주입 스크립트가 작업 트리에 없어 요청에 명시된 결함을 동등한 방식으로 재현했다. Python 3.12.14의 임시 MySQL에서 PyMySQL 실행 직전에 해당 사전의 이름 수정 SQL에만 `unlimited_visit_yn='N', visit_count=0`을 삽입했다. 두 값을 함께 바꾸면 기존 CHECK 제약을 만족해 잘못된 쓰기가 실제로 확정된다. 국가와 도시를 한 번에 하나씩 주입했다. 정상 시 신규 2건과 재방문 1건 통과, 국가 주입 시 국가 2개 하위 검사 실패·도시 통과, 도시 주입 시 반대로 도시 2개 실패·국가 통과였다. 예외·Skip 0이다.
- **재방문 경계일** — dashboard 5의 `dates`에서 중복 확정 후 유효 도시 방문 사건 1건 → 일반 여행 마지막 날인 2015-05-05 추가 후 2건 → 같은 날짜를 다시 추가해도 2건 → 05-06 추가 후 3건을 비교한다. 재방문 도시의 개수는 계속 1이므로 그 값만으로 증가를 입증할 수 없다. 별도 메모리 자료에서 05-05 행을 제외하면 1≠2, 05-06 행을 제외하면 2≠3으로 검출했다. 사건 수 단언은 동일한 사건 수를 만드는 날짜 치환까지 보증하지 않는다.
- **브라우저** — 독립 4종의 각 페이지를 만든 직후 pageerror를 수집한다. 닫기까지 오류가 없어야 해당 화면 폭의 EDGE_OK를 출력한다. 처리되지 않은 JS 실행 예외는 Node 비정상 종료 → edge 실행군 실패 → 부모 전체 회귀 실패로 전달된다. 콘솔 경고나 의도적으로 처리한 예외를 동일하게 취급하지 않는다.
- **실제 Edge 예외 주입** — 네 CJS 임시 복사본에서 리스너 등록 직후 타이머로 식별 가능한 Error를 던지고 pageerror를 기다렸다. 첫 실행에서는 달력 스크립트가 메시지를 숨겨 로그 출력까지 보완했다. 재실행에서 city-period, detail-close, calendar-filters, travel-filters 모두 고유한 QA_INJECT 메시지와 종료 코드 1, 완료 폭 없음이 확인됐다. 실제 edge 그룹도 완료 신호 없이 1로 종료됐다. 부모의 해당 상태 거부는 별도 실행기 검사에서 확인했다.

### 9.3 실행기 진단과 정리

[실행기](../../../tests/run_regression.py)의 단독 그룹 명령과 전체 명령 모두 동일한 감독 프로세스를 거친다. 작업 프로세스의 출력을 별도 스레드로 읽어 로그가 멈춰도 제한 시간이 적용된다. 초기화와 종료를 포함한 제한이며, 아래 값은 최초 실측 시간에 여유를 두었다.

|그룹|제한|근거|
|---|---:|---|
|current|900초|기존 최대 약 232초에 화면·경합 및 서버 준비 지연 여유|
|migration|300초|기존 약 45초와 독립 파이프·DDL 재실행|
|history|240초|기존 약 24초와 Git 복원·Edge 시작|
|edge|900초|스크립트별 180초 × 4와 서버 준비·정리|

- MySQL 초기화와 기동 출력을 임시 파일에 모은다. 초기화 실패, 기동 중 종료 또는 준비 시간 초과 시 임시 비밀번호를 가리고 마지막 4,000자를 상위 로그에 남긴다. 서버에 메모리상 잘못된 옵션을 추가하자 `[MY-000067] unknown variable 'qa-invalid-start-probe=1'`을 확인했다. 비밀번호는 출력되지 않았다.
- 별도 감독 실행에서 제한을 45초로 줄이고 격리 MySQL 및 120초 대기 자식을 실행했다. 시간 초과 시 실패 판정과 Windows taskkill /T /F 실행을 확인했다. 작업·서버·대기 PID 세 개가 사라졌고 임시 포트 재연결이 실패했으며 부모 소유 임시 디렉터리도 삭제됐다. 일반 회귀 제한은 변경하지 않았다. 실제 개인 서버나 개인 DB에는 접속하지 않았다.
- 강제 종료 검증은 Windows에서 이 프로세스 트리와 별도의 대기 자식을 대상으로 했다. 운영체제가 강제 종료를 거부하는 경우나 전원 차단까지 검증한 것은 아니다.

### 9.4 최종 회귀 및 대응 관계

기존 원본 260개와 추가 비교·분리 9회(총 269회)에 국가·도시 보존 검사 2개를 추가했다. 한 환경에서 현행 237개와 이관 22개를 수집하고, 과거 소스에서 별도 12개를 실행한다. 현행 수집 259개, 실제 실행 271회이며 추가된 Y/N 하위 사례 4개는 메서드 수에 더하지 않는다. 별도 Edge 4종과 실행기 자체 검사 5건도 271회 밖이다.

[설계 10절](02-test-transition-plan.md#expected), 5절 원본표, [실행 ID 목록](../../../tests/regression_ids.json)을 ID 단위로 대조했다. 원본 주 실행군 234/21/5 및 기존 추가 9회의 대응이 유지됐다. P는 국가 3·도시 2·대시보드 8·여행 방문 6·여행 3·실제 DB 4·삭제 1로 총 27건이다. 이 중 26건은 정책·저장·조회 계약, 1건은 여행 상세 문구다. Q1·Q2 재현 단언은 P로 추가하지 않았다.

|Python|현행|이관|과거|실행 합계|독립 Edge|실패/오류/Skip/누락|
|---|---:|---:|---:|---:|---:|---:|
|3.12.14|237/237|22/22|12/12|271/271|4/4|0/0/0/0|
|3.14.5|237/237|22/22|12/12|271/271|4/4|0/0/0/0|

[실행기 자체 검사](../../../tests/check_regression_runner.py)는 두 Python에서 각각 5/5 통과했다. 의도적인 결함 주입 회차는 정상 회귀 수치와 분리했다. 아래는 최종 로그 발췌다.

```text
Python 3.12.14 (main, Aug 25 2026, 14:01:42) [MSC v.1944 64 bit (AMD64)]
v24.24.0 1.62.1
START current timeout=900s
Verified private MySQL 9.7.0, REPEATABLE-READ
COLLECT current inventory=259 selected=237 mode=True
Admin button styles passed in 159.0.4402.78
Ran 237 tests in 553.405s
OK
SCENARIOS test_visit_mysql.VisitMySQLTest.test_country_edit_preserves_unlimited Y N
SCENARIOS test_visit_mysql.VisitMySQLTest.test_location_edit_preserves_unlimited Y N
COMPLETE current
START migration timeout=300s
Verified private MySQL 9.7.0, REPEATABLE-READ
COLLECT migration inventory=259 selected=22 mode=True
Ran 22 tests in 107.382s
OK
COMPLETE migration
START history timeout=240s
BASE c41b8a09d2574fc1622bb286c2f3e5fe1cc7e499 archive sha256 12ecbf836a1d1b8d96d8e9bff78a72714e6a1c14f88536f77e280e07affe48f2
Verified private MySQL 9.7.0, REPEATABLE-READ
COLLECT history inventory=260 selected=12 mode=False
Ran 12 tests in 33.994s
OK
COMPLETE history
START edge timeout=900s
Verified private MySQL 9.7.0, REPEATABLE-READ
EDGE_OK 1280
EDGE PASS city-period
EDGE_OK 1440
EDGE_OK 390
EDGE_OK 320
EDGE PASS detail-close
EDGE_OK 1280
EDGE_OK 375
EDGE_OK 320
EDGE PASS calendar-filters
EDGE_OK 1280
EDGE_OK 375
EDGE_OK 320
EDGE PASS travel-filters
COMPLETE edge
PASS originals=260 edge=4 skipped=0 missing=0
```

```text
Python 3.14.5 (tags/v3.14.5:5607950, May 10 2026, 10:43:50) [MSC v.1944 64 bit (AMD64)]
v24.24.0 1.62.1
START current timeout=900s
Verified private MySQL 9.7.0, REPEATABLE-READ
COLLECT current inventory=259 selected=237 mode=True
Admin button styles passed in 159.0.4402.78
Ran 237 tests in 547.331s
OK
SCENARIOS test_visit_mysql.VisitMySQLTest.test_country_edit_preserves_unlimited Y N
SCENARIOS test_visit_mysql.VisitMySQLTest.test_location_edit_preserves_unlimited Y N
COMPLETE current
START migration timeout=300s
Verified private MySQL 9.7.0, REPEATABLE-READ
COLLECT migration inventory=259 selected=22 mode=True
Ran 22 tests in 107.772s
OK
COMPLETE migration
START history timeout=240s
BASE c41b8a09d2574fc1622bb286c2f3e5fe1cc7e499 archive sha256 12ecbf836a1d1b8d96d8e9bff78a72714e6a1c14f88536f77e280e07affe48f2
Verified private MySQL 9.7.0, REPEATABLE-READ
COLLECT history inventory=260 selected=12 mode=False
Ran 12 tests in 36.772s
OK
COMPLETE history
START edge timeout=900s
Verified private MySQL 9.7.0, REPEATABLE-READ
EDGE_OK 1280
EDGE PASS city-period
EDGE_OK 1440
EDGE_OK 390
EDGE_OK 320
EDGE PASS detail-close
EDGE_OK 1280
EDGE_OK 375
EDGE_OK 320
EDGE PASS calendar-filters
EDGE_OK 1280
EDGE_OK 375
EDGE_OK 320
EDGE PASS travel-filters
COMPLETE edge
PASS originals=260 edge=4 skipped=0 missing=0
```

변경 파일은 이 보고서와 tests 아래 test_dashboard.py, test_visit_mysql.py, regression_ids.json, run_regression.py, check_regression_runner.py, city-period-edge.cjs, detail-close-edge.cjs, calendar-filters-edge.cjs, travel-filters-edge.cjs다. 제품 코드·DB 정의 변경은 없다. 결함 주입은 별도 프로세스의 메모리와 임시 복사본에서만 수행했다. 이번 보완에서 커밋·푸시·병합 및 3단계 착수는 하지 않았다.
