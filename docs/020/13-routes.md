# 라우트 및 API 명세서

> [6단계 최종 승인본](reports/06-backend.md#phase6-close) · 제품 코드 기준 f13bec3eae583befc7f4c226c032fe13a02a5985. 아래 사전 분석의 이동 경로는 이 안내를 우선한다.
>
> [실제 등록 목록](reports/06-logs/structure6.log)에서 정적 파일을 제외한 27개 규칙을 찾을 수 있다. 주소 뒤의 함수명이 Flask의 endpoint다. 아래는 [controllers/visits.py](../../controllers/visits.py)에서 받는 `/trips/<int:trip_id>` 이하 경로다. 두 방문 저장 경로에서 [services/visits.py](../../services/visits.py)의 read 함수가 부모 여행을 잠그고 기존 자료를 확인한 뒤 동일 연결로 save 함수를 호출한다. 1205·1213 처리 후 재진입할 때는 POST라도 조회만 하고 오류를 표시한다. [거래 경계](reports/05-mvc-design-plan.md#visit-boundary)를 참조한다.
>
> |하위 주소|방식|화면 함수 → services/visits.py|
> |---|---|---|
> |없음|GET|trip_detail → read_detail|
> |없음|저장 POST|trip_detail → read_detail → save_country_visit|
> |`/countries/<int:country_id>/locations`|GET|trip_locations → read_locations|
> |`/countries/<int:country_id>/locations`|저장 POST|trip_locations → read_locations → save_city_visit|
> |/city-order|POST|save_city_order → reorder|
> |/visits/<kind>/<int:visit_id>/score|POST|score_visit → save_score|
> |/visits/delete|POST|delete_trip_visit → delete_visit|
> |/urls|POST|update_trip_urls → replace_trip_urls|
>
> controllers/trips.py에서 /trips는 trips, /trips/add는 add_trip, /trips/<int:trip_id>/edit는 edit_trip, /trips/<int:trip_id>/delete는 delete_trip으로 연결된다. 삭제는 POST만 허용한다. 상세 및 도시 방문 요청은 controllers/visits.py의 trip_detail 및 trip_locations가 맡는다.
>
> 기존 URL과 endpoint는 유지한다. GET /, /travel, /calendar, /api/travel/options, /api/travel/search는 controllers/explore.py의 home, travel, calendar_page, travel_options, travel_search에 각각 연결한다. GET /dashboard는 controllers/stats.py의 dashboard_page로 연결한다. /dashboard/reviews는 controllers/stats.py의 review_visits_018이 처리한다. 달력과 통계 부분 응답은 각각 X-Calendar-Results, X-Dashboard-Results 및 Vary를 확인한다.
>
> /countries와 /locations의 목록, 이름 확인, 추가·수정은 controllers/masters.py에 있다. 각 check_country_name과 check_location_name은 추가·수정 두 URL을 함께 담당한다. POST 저장 성공 시 일반 화면은 302, 모달은 303으로 이동한다.

분석 기준 `main` · `6da83ffb3e7c7d6300b75479462a809c9a42e7a1` · [전체 목차](00-index.md)

[등록 목록](#등록-목록) · [조회 계약](#조회-계약) · [관리 계약](#관리-계약) · [상세 쓰기 계약](#상세-쓰기-계약)

## 등록 목록

[app.py](../../app.py)의 Flask 데코레이터 기준이다. 같은 함수의 두 주소도 각각 표기했다. 자동 HEAD·OPTIONS는 생략했다. 별도로 Flask 기본 `GET /static/<path:filename>`이 정적 파일을 제공한다. int는 정수 경로 변수다.

| 방식 | 주소 | 처리 함수 |
|---|---|---|
| GET | `/` | `home` L209 |
| GET | `/travel` | `travel` L214 |
| GET | `/dashboard` | `dashboard_page` L219 |
| GET/POST | `/dashboard/reviews` | `review_visits_018` L292 |
| GET | `/calendar` | `calendar_page` L335 |
| GET | `/api/travel/options` | `travel_options` L391 |
| GET | `/api/travel/search` | `travel_search` L457 |
| GET | `/countries` | `countries` L658 |
| GET | `/countries/add/check-name` | `check_country_name` L775 |
| GET | `/countries/<int:country_id>/edit/check-name` | `check_country_name` L775 |
| GET/POST | `/countries/add` | `add_country` L790 |
| GET/POST | `/countries/<int:country_id>/edit` | `edit_country` L874 |
| GET | `/locations` | `locations` L1074 |
| GET | `/locations/add/check-name` | `check_location_name` L1215 |
| GET | `/locations/<int:location_id>/edit/check-name` | `check_location_name` L1215 |
| GET/POST | `/locations/add` | `add_location` L1231 |
| GET/POST | `/locations/<int:location_id>/edit` | `edit_location` L1344 |
| POST | `/trips/<int:trip_id>/city-order` | `save_city_order` L1631 |
| POST | `/trips/<int:trip_id>/visits/<kind>/<int:visit_id>/score` | `score_visit` L1738 |
| POST | `/trips/<int:trip_id>/visits/delete` | `delete_trip_visit` L1841 |
| POST | `/trips/<int:trip_id>/urls` | `update_trip_urls` L1982 |
| GET/POST | `/trips/<int:trip_id>` | `trip_detail` L2023 |
| GET/POST | `/trips/<int:trip_id>/countries/<int:country_id>/locations` | `trip_locations` L2268 |
| GET | `/trips` | `trips` L2559 |
| GET/POST | `/trips/add` | `add_trip` L2642 |
| GET/POST | `/trips/<int:trip_id>/edit` | `edit_trip` L2707 |
| POST | `/trips/<int:trip_id>/delete` | `delete_trip` L2835 |

## 조회 계약

- /와 /travel은 index.html, travel.html이다. 아래 세 조회 화면은 공통 trip_id, country_id, location_id를 반복 또는 쉼표로 받는다. 빈 토큰 제외, 양의 ASCII 십진수 최대 19자리, 중복 제거다.
- /api/travel/options는 scope 생략 시 기본, calendar면 공개 여행과 방문한 장소, dashboard면 숨김 표시를 포함한다. JSON의 trip, country, location, country_visits, location_visits를 사용한다. 달력·통계는 도시 방문의 기록 국가도 국가 쌍에 포함한다. DB 오류 503이다.
- /api/travel/search는 공통 ID 외 q, kind(all/country/location 또는 국가/도시), region, status, min_score, max_score, sort, direction을 받는다. sort는 name/kind/region/status/visit_count/avg_score, 방향 asc/desc이며 잘못된 값은 각각 name/asc로 대체한다. 평가 경계는 1~10 유한수 양끝 포함이다. ID·평점 오류 400, DB 오류 503, 빈 결과도 200 `{"items":[],"total":0}`이다. 각 행은 kind, id, name, avg_score, avg_score_display, score_count 등이다.
- /calendar는 month 1~12, day는 윤년 기준 유효 일자, 기본 한국 시각 당월·오늘(다른 달 1일)이다. /dashboard는 year 1~9999, region_id 숫자 또는 unclassified, 모드별 status, sort=count/score/latest, exclude_domestic=0, calendar_only=1 기본이며 플래그는 0/1이다. 잘못된 필터 400, 정상 HTML 200, 조회 장애 503이다. X-Calendar-Results 또는 X-Dashboard-Results 값 1이면 해당 결과 조각만 준다.

## 관리 계약

GET 목록은 HTML이며 sort와 direction을 받는다. 국가·도시는 해당 ID와 이름, region_id, visit_status, visit_count로 검색하며 도시는 country_id도 받는다. 여행은 trip_name, in_date, out_date, period_start, period_end를 받는다.

| 대상 | 입력 및 분기 | 성공과 예외 |
|---|---|---|
|국가·도시 check-name|name, name_ko, 도시는 country_id. 수정 주소는 자신 제외|JSON duplicate 불리언. 빈 이름은 false|
|국가 추가·수정|country_name, country_name_ko, region_id, 모드별 상태, 018 map_code|GET 폼, POST 성공 목록 이동, 모달 성공 상세 이동. 중복·대륙 오류 폼 확인|
|도시 추가·수정|country_id, location_name, location_name_ko, region_id, 모드별 상태|같은 국가 내 중복 확인. GET 폼과 모달, 성공 목록 또는 상세 이동|
|여행 추가·수정|trip_name, trip_memo, in_date, out_date, calendar_visible_yn, 018 trip_type|GET 폼, 성공 이동 또는 상세 편집 saved. 잘못된 018 목적·날짜 422, 검토 필요 409 가능|
|여행 삭제|경로 trip_id, 선택 modal=delete|논리 삭제 후 /trips 이동, 모달 204|
|중복 검토|GET 후보, POST kind, life_visit_id, ordinary_visit_id, state|성공 303, 비활성 404, 변경 409, 검증 422|

관리 화면의 modal=add/edit/detail은 단독 화면과 다른 HTML 또는 이동 경로를 선택한다. 국가 상세 country_tab=trips, city_name, city_page와 도시 from_country, 여행 from_country/from_location은 복귀 맥락이다. 구 사전 입력은 visit_status와 unlimited_visit_yn, 018은 pick_yn을 사용한다.

## 상세 쓰기 계약

기본은 폼이다. `X-Trip-Detail: 1`을 붙인 POST는 detail_submission() 경로다. 요약 GET은 modal=detail, 전체 GET은 여행 타임라인, 국가별 locations GET은 도시 화면이다. 공통 실패로 대상 없음 404, 잘못된 동작 400, 버전·확인 충돌 409, 입력 검증 422가 있다. 모든 경로가 같은 오류 본문을 보장하지 않는다.

| 함수 | 요청 본문 | 응답과 주의점 |
|---|---|---|
|trip_detail|action=add/edit, country_id, in_date, out_date, 수정 trip_country_id|상세 saved=true 또는 일반 이동. 기존 평가 제거 확인 confirm_score|
|trip_locations|action=add/edit, location_id, location_in, location_out, 수정 trip_location_id, memo, urls, visit_version, 018 trip_country_id(auto/번호/빈 값)|상세 saved=true 또는 일반 이동. 변경 확인 confirm_change, 오래된 상세 409|
|save_city_order|JSON 객체 version 문자열, groups는 방문 번호 배열의 배열|200 saved=true, 그룹 구성 불일치 400, 버전·잠금 409|
|score_visit|kind 경로 country/location, action=save/cancel, target_id, 저장 시 score|상세 saved와 score(취소 null), 일반 303. 대상 변경 409, PICK 저장 422|
|delete_trip_visit|상세 헤더 필수, kind, visit_id, 필요 시 confirmed_score·visit_version|deleted=true, 연결 도시·평가 변경 409, 결과 불명 500|
|update_trip_urls|urls(JSON 배열 문자열), trip_urls_version 각 1회만. 추가 필드·파일 거부|200 saved=true, 이전 버전·잠금 409, 크기 제한 413, 형식 422, 표 부재 503|

018 방문은 visit_purpose와 필요 시 review_choices JSON을 사용한다. 409의 review_candidates는 사용자 결정을 위한 응답이다. 링크 항목은 선택 id·title·platform과 url, 도시만 visit_date를 저장한다. 여행 링크는 전체 목록 교체 의미이므로 빈 배열은 전부 삭제를 뜻한다. [비즈니스 정책 정의서](14-policy.md)과 [현행 아키텍처 설계서 AS-IS](11-architecture.md)을 함께 확인한다.
