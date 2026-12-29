# 자동화 테스트 현황 및 명세서

분석 기준 `main` · `6da83ffb3e7c7d6300b75479462a809c9a42e7a1` · [전체 목차](00-index.md)

[정적 집계](#정적-집계) · [실행기와 격리](#실행기와-격리) · [실행 조건과 브라우저](#실행-조건과-브라우저) · [동일성 판정과 공백](#동일성-판정과-공백)

> 아래 내용은 사전 분석 당시 기록이다. 020 2단계부터 실행 명령은 [실행 가이드](06-testing.md#격리-회귀-실행), 현행 실행군과 원본 대응은 [2단계 보고서](reports/02-test-transition.md)를 참조한다.

## 정적 집계

tests/test_*.py 20개에서 test_ 메서드 260개를 구문 분석으로 집계했다. 실행 결과나 커버리지 수치와 구별한다.

| 파일 | 수 | 검증 범위 | 첫 사례 |
|---|---:|---|---|
| [test_018_expand_mysql.py](../../tests/test_018_expand_mysql.py) | 14 | 이관 재개·FK·검토 수명·경합·018 CRUD | `test_interrupted_prepare_and_review_lifecycle` |
| [test_018_independent_review.py](../../tests/test_018_independent_review.py) | 9 | 중복과 관측 연도·혼합 목적 독립 사례 | `test_c1_nonoverlap_keeps_life_history_and_first_year` |
| [test_calendar.py](../../tests/test_calendar.py) | 11 | 달력 공개·날짜·부분 응답·DB 실패 | `test_life_record_is_excluded_from_calendar_only` |
| [test_countries.py](../../tests/test_countries.py) | 24 | 국가 검색·등록·수정·중복·대화창 | `test_list_opens_country_detail_and_keeps_search_and_sort` |
| [test_dashboard.py](../../tests/test_dashboard.py) | 27 | 017 무기한·연도·평가·조회 범위 | `test_open_ended_visits_preserve_normal_trip_metrics` |
| [test_dashboard_018.py](../../tests/test_dashboard_018.py) | 8 | 018 국가 합집합·목적·달력 | `test_country_filter_preserves_union_independent_of_city_status` |
| [test_dashboard_018_http.py](../../tests/test_dashboard_018_http.py) | 3 | 018 요청 검증·오류 복구 | `test_padded_sentinel_is_rejected_before_trip_write` |
| [test_dashboard_browser.py](../../tests/test_dashboard_browser.py) | 1 | 데스크톱·모바일 필터 | `test_desktop_and_mobile_filters` |
| [test_locations.py](../../tests/test_locations.py) | 17 | 도시 이름·필터·등록·수정 오류 | `test_location_list_searches_both_names_and_displays_fallback_name` |
| [test_purpose_018.py](../../tests/test_purpose_018.py) | 7 | 우선순위·관측 날짜·부모 분류 | `test_purpose_priority_and_pick` |
| [test_rating_browser.py](../../tests/test_rating_browser.py) | 6 | Edge 관리·평점·정렬·링크·순서 | `test_admin_button_styles_in_edge` |
| [test_region_validation.py](../../tests/test_region_validation.py) | 4 | 대륙 형식·존재·빈 값 | `test_invalid_region_formats_do_not_write` |
| [test_travel.py](../../tests/test_travel.py) | 10 | 검색 통합·평점 경계·정렬 | `test_reject_invalid_detail_filters` |
| [test_trip_countries.py](../../tests/test_trip_countries.py) | 23 | 국가와 도시 기간·회차·미확정 | `test_city_period_boundaries` |
| [test_trip_urls.py](../../tests/test_trip_urls.py) | 16 | 019 검증·스키마·동시 저장·삭제·롤백·입력 한도 | `test_boundaries_and_defaults` |
| [test_trips.py](../../tests/test_trips.py) | 14 | 여행 공개·검색·추가·수정·논리 삭제 | `test_visibility_validation` |
| [test_visit_count_views.py](../../tests/test_visit_count_views.py) | 4 | 013 실제 횟수·CLI 결과 검증 | `test_live_counts` |
| [test_visit_delete.py](../../tests/test_visit_delete.py) | 12 | 방문 삭제 보호·평가 변경·커밋 오류 | `test_rating_warning_data_is_per_visit` |
| [test_visit_mysql.py](../../tests/test_visit_mysql.py) | 46 | 실DB 방문·통계·잠금·메모·정렬 | `test_dashboard_open_ended_year_options` |
| [test_world_map.py](../../tests/test_world_map.py) | 4 | 지도 키·지형·오프라인 SVG | `test_unique_exact_keys_and_geometry` |

## 실행기와 격리

[run_regression.py](../../tests/run_regression.py)는 TemporaryDirectory에 별도 서버를 초기화한다. 임의 루프백 포트를 선택하고 표준 포트를 거부한다. 실제 데이터 디렉터리·포트와 REPEATABLE-READ(트랜잭션 내 일관된 읽기)를 검사한다. PyMySQL 연결을 패치해 다른 대상과 소켓·설정 파일 사용을 거부한다. 종료 시 SHUTDOWN 후 필요하면 프로세스를 종료하고 임시 폴더를 정리한다.

test_visit_mysql과 test_018_expand_mysql은 임의 스키마를 만든 뒤 addCleanup에 삭제를 등록하고 필요한 DDL과 합성 행을 넣는다. test_trip_urls는 두 준비 절차를 재사용한다. test_visit_count_views의 통합 클래스는 별도 Windows 명명 파이프와 네트워크 비활성 서버를 쓰며 CLI 출력 종료 표식도 검사한다.

default는 018 비활성으로 시작한다. 018-split의 SplitResult.startTest는 LEGACY에 지정한 11개 모듈을 테스트별로 구 모드로 바꾼다. test_rating_browser.RatingBrowserTest.test_trip_urls_in_edge는 예외다. 실행기는 발견 수 260 미만, 실행 수 불일치, 실패·오류 또는 건너뜀이 있으면 성공 처리하지 않는다. 명령은 [자동화 테스트 이해 및 실행 가이드](06-testing.md) 참조.

## 실행 조건과 브라우저

| 조건 미충족 시 Skip | 대상 |
|---|---|
|TRAVEL_TEST_MYSQL=1|test_visit_mysql, test_018_expand_mysql, test_trip_urls의 TripURLs·ExpandedURLs|
|위 조건과 TRAVEL_TEST_EDGE=1|test_rating_browser|
|TRAVEL_TEST_DASHBOARD_BROWSER=1|test_dashboard_browser. Python Playwright 사용, TRAVEL_TEST_CHROMIUM_BIN 또는 chromium 탐색 후 Edge 대체|
|Windows 및 TRAVEL_TEST_MYSQL_BIN 설정|test_visit_count_views의 VisitCountViewsTest|
|node 실행 파일 탐색 성공|test_world_map의 ECharts SVG 렌더 검사|

실행기가 플래그를 켜도 필수 모듈이나 실행 파일이 없으면 오류가 날 수 있다. 외부 Node 모듈은 NODE_PATH 검색 경로도 확인한다.

| 스크립트 | 검사 | Python 호출 |
|---|---|---|
| [admin-buttons-edge.cjs](../../tests/admin-buttons-edge.cjs) | 관리 버튼 스타일 | test_rating_browser.py |
| [calendar-filters-edge.cjs](../../tests/calendar-filters-edge.cjs) | 달력 필터 | 별도 |
| [city-order-edge.cjs](../../tests/city-order-edge.cjs) | 도시 순서 | test_rating_browser.py |
| [city-period-edge.cjs](../../tests/city-period-edge.cjs) | 도시 기간 폼 | 별도 |
| [detail-close-edge.cjs](../../tests/detail-close-edge.cjs) | 상세 닫기 | 별도 |
| [rating-edge.cjs](../../tests/rating-edge.cjs) | 평가 | test_rating_browser.py |
| [travel-filters-edge.cjs](../../tests/travel-filters-edge.cjs) | 탐색 상세 필터 | 별도 |
| [travel-sort-edge.cjs](../../tests/travel-sort-edge.cjs) | 탐색 정렬 | test_rating_browser.py |
| [trip-urls-edge.cjs](../../tests/trip-urls-edge.cjs) | 여행 링크 | test_rating_browser.py |
| [visit-details-edge.cjs](../../tests/visit-details-edge.cjs) | 도시 메모와 링크 | test_rating_browser.py |
| [world-map-ssr.cjs](../../tests/world-map-ssr.cjs) | 지도 서버측 렌더링 | test_world_map.py |

별도 실행 시 city-period-edge.cjs는 자체 폼을 구성한다. 나머지 세 파일은 격리 앱의 루프백 URL을 첫 인자로 받는다. 달력과 탐색 필터는 해당 화면 주소, detail-close는 두 화면에 접근 가능한 앱 주소가 필요하다. 합성 자료에 선택할 행이 있는지 확인한다. 실행 형식은 `node tests/city-period-edge.cjs` 또는 `node tests/travel-filters-edge.cjs $travelUrl`이다.

## 동일성 판정과 공백

- 같은 합성 자료·모드·라이브러리로 전후 실행한다. 상태와 Content-Type, Vary, JSON 키와 정렬, 폼 오류 후 입력 유지, 실제 재조회 값과 부수 변경을 대조한다. 임시 포트·시각·임의 번호는 비교에서 매핑한다.
- 한 여행에 동일 도시 두 회차 → 횟수 1과 평가 2건, 미확정 도시 → 국가 삭제 거부, 두 창의 019 같은 버전 저장 → 이전 버전 거부 및 부분 쓰기 없음, 숨김 → 달력 제외와 통계 옵션 복귀를 기준 사례로 삼는다. 018은 공통 관측 연도가 없는 중복, PICK 평가 거부, 부모 변경 후 재검토도 포함한다.
- [019 당시 기록](../019-trip-urls.md)의 전역 018 실행에는 기존 픽스처와의 실패가 남았다. 현재 SHA의 실패 수로 전용할 수 없다. split 성공도 모든 레거시 사례가 018에서 통과했다는 증거가 아니다.
- 위 표의 별도 CJS는 Python 테스트에서 파일명 직접 호출을 찾지 못했다. 다른 외부 실행 여부는 미확인이다. 대용량 지연, 외부 서버의 권한·프록시 제한과 실제 복원 성공은 이 회귀만으로 보장되지 않는다.
