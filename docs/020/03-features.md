# 주요 기능별 동작 해설서

> **6단계 독립 QA 보완** · 국가 방문은 trip_detail → read_detail → save_country_visit, 도시는 trip_locations → read_locations → save_city_visit 순이다. GET과 잠금 실패 뒤의 재조회는 마지막 저장 함수를 건너뛴다. 저장 버튼을 한 번 눌렀는데 연결이 두 번 보이면 첫 거래의 rollback·close 뒤 조회만 했는지 [오류 비교 기록](reports/06-logs/retry-order.log)에서 확인한다. 입력 오류 메시지가 사라졌다면 read_detail·read_locations의 error 판정과 controllers/visits.py의 _visit_response를 함께 확인한다.
>
> [6단계 작업본](reports/06-backend.md) · 6-6 자체 검증 시점, 기준 a2fa622ca04429fc340c2931c01056398a3cd3b9. 아래 사전 분석의 이동 경로는 이 안내를 우선한다.
>
> **저장 장애를 좁히는 순서** · 브라우저에서 요청 경로, 전송값, 응답 코드와 본문을 확인한다. 아래 함수는 왼쪽부터 controllers, services, repositories 순이다. 같은 이름이라도 디렉터리를 구분한다.
>
> |화면|처리 경로|먼저 확인할 내용|
> |---|---|---|
> |국가·도시 편집|masters.edit_country 또는 edit_location → country_form 또는 location_form → save_country 또는 save_location → update_country 또는 update_location|이름 확인 요청과 실제 저장은 별개다. tests/test_countries.py와 test_locations.py에서 입력 순서를 확인한다.|
> |여행 수정|trips.edit_trip → trips.edit_trip → trips.get_trip 및 update_trip|여행 목적을 바꾸면 검토 후보가 달라질 수 있다. services/reviews.py도 확인한다.|
> |여행 상세|visits.trip_detail → read_detail → load_timeline|귀속되지 않은 도시는 group_trip_cities와 pending, 순서는 timeline_order에서 확인한다.|
> |평점·순서|visits.score_visit → save_score → write_score, save_city_order → reorder → update_order|대상 ID와 정렬 버전이 화면을 연 시점과 달라졌는지 본다.|
> |여행 링크|visits.update_trip_urls → replace_trip_urls → links.save_trip_urls|여행 링크의 버전과 도시 메모의 방문 버전은 다르다. tests/test_trip_urls.py를 참조한다.|
>
> 도시 방문 저장 오류는 controllers/visits.py의 trip_locations → services/visits.py의 read_locations → save_city_visit 순으로 확인한다. 잠금 실패 후 reload가 오면 같은 요청에서 저장 없이 다시 조회한다. 이때 상세 요청은 오류 JSON과 422, 일반 폼은 입력값이 남은 화면과 200을 받는다. tests/test_visit_mysql.py의 test_link_dates에서 링크 변경 롤백을 확인한다.
>
> 중복 검토 화면에서 controllers/stats.py의 review_visits_018이 목록 조회는 services/reviews.py의 list_candidates로, 판정 저장은 decide로 넘긴다. 검토 대상이 사라졌다면 최초 조회와 잠금 후 재조회 중 어디서 사라졌는지 tests/coverage_races.py의 test_review_delete_race와 비교한다.
>
> 여행 탐색에서 평점 표시가 다르면 travel.html → travel.js → GET /api/travel/search → controllers/explore.py의 travel_search → services/explore.py의 search → repositories/explore.py의 search_records 순으로 확인한다. 원본 avg_score와 controllers/inputs.py의 format_average_score가 만든 avg_score_display를 구분한다. tests/test_travel.py에서 필터와 정렬을 확인한다. 달력은 calendar_page → month → fetch_calendar_rows → calendar_view.build_month 순이다.
>
> 국가 추가 폼 → POST /countries/add → add_country → country_form → save_country 순으로 추적한다. 기존 상태 필드를 보내면 안내가 표시되고 이름 잠금을 요청하지 않는다. 수정은 edit_country에서 기존 행을 읽기 전에 한글 이름 잠금을 요청한다. tests/test_countries.py의 test_invalid_visit_status_rejected_on_add_and_edit에서 두 경로의 차이를 확인할 수 있다.

분석 기준 `main` · `6da83ffb3e7c7d6300b75479462a809c9a42e7a1` · [전체 목차](00-index.md)

[읽는 법](#읽는-법) · [장소와 여행 관리](#장소와-여행-관리) · [상세와 회차](#상세와-회차) · [찾기와 집계](#찾기와-집계)

## 읽는 법

각 항목은 화면 → 요청 → 처리 → 영향 순이다. 함수는 별도 표시가 없으면 `app.py`, HTML은 `templates/`, JS는 `static/js/` 기준이다. 테스트 약칭 `travel`은 `tests/test_travel.py`를 뜻한다. 주소의 {t}는 여행, {c}는 국가, {v}는 방문 번호다. 입력과 응답은 [라우트 및 API 명세서](13-routes.md), 경계값은 [비즈니스 정책 정의서](14-policy.md) 참조.

## 장소와 여행 관리

- **시작과 이동**. `/`의 home은 index.html, `/travel`의 travel은 travel.html을 연다. base.html의 메뉴와 현재 경로 표시, _record_dialog.html과 record-dialog.js의 목록 위 대화창은 별개다. 첫 HTML이 떠도 검색 데이터는 후속 요청에서 실패할 수 있다. 두 진입 함수 자체는 DB를 읽지 않는다. travel과 rating_browser로 탐색 진입과 관리 버튼을 확인한다.
- **국가 사전**. countries/list.html에서 `/countries` → countries가 country_list와 region_list, country_visit_count_view를 읽는다. /countries/add와 /countries/{c}/edit의 add_country·edit_country는 _form.html 입력을 검사한다. name-check.js의 사전 확인 뒤에도 country_name_exists로 다시 검사한다. 요약에서 _cities.html과 _linked_trips.html로 도시·여행을 찾는다. 국가명과 018 map_code 변경은 검색·지도에도 영향을 준다. countries, region_validation, world_map 참조.
- **도시 사전**. locations/list.html → `/locations`의 locations, /locations/add와 /locations/{id}/edit의 add_location·edit_location. locations/_form.html에서 국가를 고르면 location_name_exists가 해당 국가 내 이름을 비교한다. location_list와 country_list, region_list, location_visit_count_view를 확인한다. 과거 방문의 국가와 현재 소속이 다르면 상세의 불일치 표시와 순서 편집까지 확인한다. locations, region_validation, trip_countries 참조.
- **여행 일정**. trips/list.html → `/trips`의 trips에서 이름·기간을 검색한다. trips/_form.html → /trips/add 또는 /trips/{t}/edit → add_trip·edit_trip이 날짜, 이름, 메모, 달력 표시와 018 목적을 trip_list에 기록한다. /trips/{t}/delete → delete_trip은 삭제 표시만 바꾼다. 목록에서 사라질 때 탐색 집계와 통계도 확인한다. trips, visit_mysql, dashboard_018_http 참조.

## 상세와 회차

- **국가 방문**. trips/_detail.html의 여행 상세 → `/trips/{t}` → trip_detail이 trips/detail.html을 만든다. load_timeline으로 trip_country_list와 trip_location_list를 읽고 group_trip_cities로 묶는다. add/edit는 같은 여행·국가의 기간 중복을 검사한다. 국가 회차 변경은 도시 귀속과 기존 평가에 영향을 준다. trip_countries, visit_mysql 참조.
- **도시 방문**. 상세와 trips/locations.html → `/trips/{t}/countries/{c}/locations` → trip_locations. city-period.js의 기간 검사와 서버 검사를 함께 본다. location_list에서 대상을 확인하고 trip_location_list에 기록한다. 018의 purpose_018.classify_parent는 동일 여행·국가 안에서 부모를 찾는다. 미확정이면 삭제 차단과 목적 상속을 확인한다. trip_countries, purpose_018, 018_expand_mysql 참조.
- **같은 날 순서**. trips/detail.html과 trip-detail.js → `/trips/{t}/city-order` → save_city_order. timeline_order가 같은 경로·도착일의 이동 가능 그룹을 만든다. 서버가 그룹 구성과 버전을 대조하고 변경 그룹의 trip_location_list.sort_order를 1부터 갱신한다. 회차 병합 뒤 다시 확인한다. visit_mysql, rating_browser 참조.
- **방문 삭제**. trip-detail.js → `/trips/{t}/visits/delete` → delete_trip_visit. 국가 삭제 전 country_delete_block이 연결 도시와 미확정 도시를 검사한다. 방문 행의 실제 삭제로 연결 평점, 해당 도시 링크와 018 검토가 연쇄 삭제될 수 있다. 횟수와 평균도 재확인한다. visit_delete, visit_mysql 참조.
- **평점**. 상세에서 `/trips/{t}/visits/{kind}/{v}/score` → score_visit. trip_country_score 또는 trip_location_score 한 행을 저장·교체·취소한다. country_score_view·location_score_view가 탐색기 평균을 만든다. 여행 전체 평점과 구분한다. visit_mysql, rating_browser, travel 참조.
- **도시 메모와 링크 016**. 상세의 도시 편집 → trip_locations → visit_details.py의 load_details·parse_details·save_urls. trip_location_list.memo와 trip_location_url을 같은 저장에서 처리한다. 기간 단축 시 링크 날짜를 확인한다. dashboard_018의 링크 유무와 도시 변경 확인에도 영향이 있다. visit_mysql, rating_browser의 visit-details-edge.cjs 참조.
- **여행 링크 019**. 전체 상세 trips/detail.html → trip-detail.js → `/trips/{t}/urls` → update_trip_urls → trip_urls.py의 load_trip_urls·parse_trip_urls·save_trip_urls. trip_url 전체 목록에서 빠진 기존 행은 삭제된다. 취소 시 전송 여부, 저장 후 순서, 다른 창의 충돌을 확인한다. 도시 링크와 검증기를 공유한다. trip_urls, rating_browser의 trip-urls-edge.cjs 참조.

## 찾기와 집계

- **방문 목적과 횟수**. 사전과 상세, 탐색 결과에서 `/countries`·`/locations`·`/api/travel/search`의 countries·locations·travel_search를 비교한다. 018은 trip_list.trip_type과 두 방문표의 visit_purpose를 migrations/018_summary_views.sql에서 합성한다. 국가·도시 count 뷰와 dashboard_018.py의 visit_events 사용 경로를 구별한다. 목적 변경은 달력·통계·평점 허용 조건에 영향을 준다. visit_count_views, purpose_018, 018_expand_mysql 참조.
- **탐색기**. travel.html과 travel.js에서 입력·열 클릭 → `/api/travel/options`의 travel_options와 `/api/travel/search`의 travel_search. 국가·도시 사전에 횟수·평균 뷰를 붙여 통합 결과를 만든다. 필터 후보는 travel-filters.js를 통해 달력·통계도 사용한다. travel, rating_browser 참조.
- **만년달력**. calendar.html → calendar-filters.js → `/calendar`의 calendar_page → calendar_view.py의 build_month. 공개 여행과 국가·도시 방문, 018 목적 뷰를 읽고 연도가 다른 같은 월일을 모아 _calendar_results.html을 바꾼다. 윤일과 숨긴 여행이 통계 기본 범위에 미치는 영향을 확인한다. calendar, visit_mysql, dashboard_018 참조.
- **통계와 지도**. dashboard.html → dashboard.js → `/dashboard`의 dashboard_page → dashboard.py 또는 dashboard_018.py의 load_dashboard·build_dashboard. 지역·장소·여행·방문·평가 및 도시 링크 정보를 조합해 _dashboard_results.html로 지표와 순위를 돌려준다. 018 지도는 country_list.map_code, dashboard-world-map.js와 world-map.js의 키 연결도 확인한다. dashboard, dashboard_018, dashboard_browser, world_map 참조.
- **018 중복 검토**. dashboard_reviews.html → `/dashboard/reviews` → review_visits_018 → review_018.py의 load_reviews·save_review. 다른 여행의 LIFE와 일반·출장 방문 쌍을 trip_country_review 또는 trip_location_review에 기록한다. trips/confirm_review.html은 저장 중 후보 확인 경로다. 원본 방문 유지와 연도별 통계 변화를 함께 확인한다. 018_independent_review, 018_expand_mysql 참조.
