# 디렉터리 및 소스 파일 안내서

> **방문 요청의 거래 책임** · [controllers/visits.py](../../controllers/visits.py)의 trip_detail·trip_locations가 요청을 받아 [services/visits.py](../../services/visits.py)의 read_detail(국가)·read_locations(도시)를 각각 호출한다. 두 read 함수는 GET과 POST 모두에서 연결을 열고 닫는다. 저장 POST에서는 먼저 부모 여행 행을 잠그고 같은 연결과 커서를 save_country_visit·save_city_visit에 넘긴다. 저장 함수가 성공 시 commit하고, 상위 read 함수는 예외 처리와 연결 종료를 맡는다. GET과 잠금 오류 후 재조회에서는 저장 함수를 호출하지 않는다. [실제 책임 경계](reports/05-mvc-design-plan.md#visit-boundary)를 참고한다.
>
> [6단계 최종 승인본](reports/06-backend.md#phase6-close) · 제품 코드 기준 f13bec3eae583befc7f4c226c032fe13a02a5985. 아래 사전 분석의 이동 경로는 이 안내를 우선한다.
>
> **주소에서 파일 찾기** · app.py의 add_url_rule에서 view_func를 찾는다. 예를 들어 trip_pages는 controllers.trips의 별칭이다. Controller는 요청과 HTTP 응답, Service는 업무 판단과 거래 종료, Repository는 전달받은 커서로 SQL 실행을 담당한다. View는 기존 templates와 static 파일이다. [기능별 추적](03-features.md) · [DB 경계](04-data.md) · [주소별 함수](13-routes.md) · [전체 함수 목록](reports/06-logs/structure6.log)
>
> 검토 화면은 controllers/stats.py에서 시작하지만 저장은 services/reviews.py와 repositories/reviews.py가 맡는다. 방문 관련 함수는 services/visits.py 안에서 조회·저장 요청 조정과 거래 범위 관리(read_detail·read_locations), 변경 검증·저장·성공 확정(save_country_visit·save_city_visit), 정렬(reorder), 평점(save_score), 삭제(delete_visit), 여행 링크(replace_trip_urls)로 찾아간다. trip_urls.py와 visit_details.py에는 입력 해석 등 DB와 독립된 처리가 남는다.
>
> 여행 목록과 등록·수정·삭제는 [controllers/trips.py](../../controllers/trips.py) → [services/trips.py](../../services/trips.py) → [repositories/trips.py](../../repositories/trips.py) 순으로 찾는다. 여행 상세와 도시 방문 편집은 [controllers/visits.py](../../controllers/visits.py) → [services/visits.py](../../services/visits.py) → repositories/visits.py와 repositories/links.py 순으로 확인한다.
>
> [app.py](../../app.py)는 URL과 화면 함수를 연결한다. 홈과 탐색은 [controllers/explore.py](../../controllers/explore.py), 평점 표시와 요청 보조 함수는 [controllers/inputs.py](../../controllers/inputs.py), 기간 판정은 [services/periods.py](../../services/periods.py)에서 찾는다. 조회 요청은 controllers에서 입력을 읽고 services에서 연결·계산을 관리하며 repositories에서 SQL을 실행한다.
>
> 국가·도시는 [controllers/masters.py](../../controllers/masters.py)가 폼과 화면을 연결한다. [services/masters.py](../../services/masters.py)에서 검증과 저장 순서를, [repositories/masters.py](../../repositories/masters.py)에서 실제 SQL과 잠금을 확인한다.

분석 기준 `main` · `6da83ffb3e7c7d6300b75479462a809c9a42e7a1` · [전체 목차](00-index.md)

[읽기 지도](#읽기-지도) · [실행 파일](#실행-파일) · [화면과 자산](#화면과-자산) · [보조 디렉터리](#보조-디렉터리)

## 읽기 지도

루트의 `app.py`에서 주소를 찾고, 함수 끝의 `render_template`이나 `jsonify`에서 결과를 받는 쪽으로 이동한다. 반대로 저장 문제는 HTML의 name → JS 전송 → request.form → SQL 순서가 빠르다. 표의 규모는 빈 줄을 포함한 물리 행 수다. 상세 호출은 [현행 아키텍처 설계서 AS-IS](11-architecture.md), 테스트 파일은 [자동화 테스트 현황 및 명세서](15-tests.md)에서 다룬다.

## 실행 파일

| 경로 | 행 | 역할 또는 참조 |
|---|---:|---|
| [app.py](../../app.py) | 2865 | Flask 진입·요청·SQL·응답 |
| [calendar_view.py](../../calendar_view.py) | 83 | 월일 투영 |
| [config.py](../../config.py) | 20 | 환경 로딩·필수값 검사 |
| [dashboard.py](../../dashboard.py) | 471 | 017 집계 |
| [dashboard_018.py](../../dashboard_018.py) | 316 | 018 집계 |
| [db.py](../../db.py) | 34 | 연결·모드 보호 |
| [purpose_018.py](../../purpose_018.py) | 274 | 목적·날짜·중복 규칙 |
| [review_018.py](../../review_018.py) | 114 | 검토 저장·재판정 |
| [trip_urls.py](../../trip_urls.py) | 51 | 여행 링크 차이 저장 |
| [visit_details.py](../../visit_details.py) | 151 | 도시 상세·공통 링크 검증 |
| [scripts/build_world_map.py](../../scripts/build_world_map.py) | 66 | 지도 자료 생성 |
| [scripts/migrate_018.py](../../scripts/migrate_018.py) | 141 | 전환 단계 제어 |
| [scripts/migrate_018_data.py](../../scripts/migrate_018_data.py) | 124 | 분류·부모 연결·뷰 |
| [scripts/migrate_018_expand.py](../../scripts/migrate_018_expand.py) | 182 | 확장 열·키·검토표 |


## 화면과 자산

`extends`는 공통 틀을 물려받고 `include`는 그 위치에 다른 조각을 끼운다. 아래 표는 정적으로 적힌 참조다. 참조가 없는 조각도 서버가 직접 반환할 수 있다. 관리 폴더의 list는 목록, add/edit는 단독 화면, _form은 공유 입력, _detail은 요약이다. trips/detail과 trips/locations는 방문 관리, confirm 두 파일은 재확인 경로다.

| 경로 | 행 | 역할 또는 참조 |
|---|---:|---|
| [templates/018_maintenance.html](../../templates/018_maintenance.html) | 7 | base.html |
| [templates/_calendar_results.html](../../templates/_calendar_results.html) | 14 | 독립 본문 또는 부분 응답 |
| [templates/_dashboard_results.html](../../templates/_dashboard_results.html) | 141 | 독립 본문 또는 부분 응답 |
| [templates/_linked_trips.html](../../templates/_linked_trips.html) | 35 | 독립 본문 또는 부분 응답 |
| [templates/_record_dialog.html](../../templates/_record_dialog.html) | 8 | js/record-dialog.js |
| [templates/_travel_filters.html](../../templates/_travel_filters.html) | 31 | 독립 본문 또는 부분 응답 |
| [templates/base.html](../../templates/base.html) | 10 | css/travel.css, css/archive.css |
| [templates/calendar.html](../../templates/calendar.html) | 18 | base.html, _travel_filters.html, _calendar_results.html, css/travel-filters.css, js/travel-filters.js, js/calendar-filters.js |
| [templates/countries/_cities.html](../../templates/countries/_cities.html) | 46 | 독립 본문 또는 부분 응답 |
| [templates/countries/_detail.html](../../templates/countries/_detail.html) | 46 | countries/_cities.html, _linked_trips.html |
| [templates/countries/_form.html](../../templates/countries/_form.html) | 63 | 독립 본문 또는 부분 응답 |
| [templates/countries/add.html](../../templates/countries/add.html) | 12 | base.html, countries/_form.html, js/name-check.js |
| [templates/countries/edit.html](../../templates/countries/edit.html) | 12 | base.html, countries/_form.html, js/name-check.js |
| [templates/countries/list.html](../../templates/countries/list.html) | 100 | base.html, _record_dialog.html, js/name-check.js |
| [templates/dashboard.html](../../templates/dashboard.html) | 47 | base.html, _travel_filters.html, _dashboard_results.html, _record_dialog.html, css/travel-filters.css, css/dashboard.css, js/name-check.js, js/travel-filters.js, js/world-map.js, js/dashboard-world-map.js, js/dashboard.js |
| [templates/dashboard_reviews.html](../../templates/dashboard_reviews.html) | 12 | base.html |
| [templates/error.html](../../templates/error.html) | 6 | base.html |
| [templates/index.html](../../templates/index.html) | 1 | base.html |
| [templates/locations/_detail.html](../../templates/locations/_detail.html) | 34 | _linked_trips.html |
| [templates/locations/_form.html](../../templates/locations/_form.html) | 72 | 독립 본문 또는 부분 응답 |
| [templates/locations/add.html](../../templates/locations/add.html) | 12 | base.html, locations/_form.html, js/name-check.js |
| [templates/locations/edit.html](../../templates/locations/edit.html) | 12 | base.html, locations/_form.html, js/name-check.js |
| [templates/locations/list.html](../../templates/locations/list.html) | 111 | base.html, _record_dialog.html, js/name-check.js |
| [templates/travel.html](../../templates/travel.html) | 174 | _travel_filters.html, css/travel.css, css/travel-filters.css, js/travel-filters.js, js/travel.js |
| [templates/trips/_detail.html](../../templates/trips/_detail.html) | 20 | trips/_info.html |
| [templates/trips/_form.html](../../templates/trips/_form.html) | 49 | 독립 본문 또는 부분 응답 |
| [templates/trips/_info.html](../../templates/trips/_info.html) | 13 | 독립 본문 또는 부분 응답 |
| [templates/trips/add.html](../../templates/trips/add.html) | 9 | base.html, trips/_form.html |
| [templates/trips/confirm_review.html](../../templates/trips/confirm_review.html) | 19 | base.html |
| [templates/trips/confirm_score.html](../../templates/trips/confirm_score.html) | 19 | base.html |
| [templates/trips/detail.html](../../templates/trips/detail.html) | 227 | base.html, trips/_form.html, css/trip-detail.css, js/city-period.js, js/trip-detail.js |
| [templates/trips/edit.html](../../templates/trips/edit.html) | 9 | base.html, trips/_form.html |
| [templates/trips/list.html](../../templates/trips/list.html) | 90 | base.html, _record_dialog.html |
| [templates/trips/locations.html](../../templates/trips/locations.html) | 115 | base.html, js/city-period.js |

| 경로 | 행 | 역할 또는 참조 |
|---|---:|---|
| [static/js/calendar-filters.js](../../static/js/calendar-filters.js) | 87 | 달력 결과 교체 |
| [static/js/city-period.js](../../static/js/city-period.js) | 75 | 도시 기간 검사 |
| [static/js/dashboard-world-map.js](../../static/js/dashboard-world-map.js) | 22 | 대시보드 지도 연결 |
| [static/js/dashboard.js](../../static/js/dashboard.js) | 148 | 통계 갱신 |
| [static/js/name-check.js](../../static/js/name-check.js) | 52 | 이름 중복 확인 |
| [static/js/record-dialog.js](../../static/js/record-dialog.js) | 173 | 관리 대화창 |
| [static/js/travel-filters.js](../../static/js/travel-filters.js) | 213 | 공통 상세 필터 |
| [static/js/travel.js](../../static/js/travel.js) | 424 | 탐색 결과·정렬 |
| [static/js/trip-detail.js](../../static/js/trip-detail.js) | 610 | 방문·링크·순서 편집 |
| [static/js/world-map.js](../../static/js/world-map.js) | 107 | 지도 자산 로딩·렌더링 |
| [static/css/archive.css](../../static/css/archive.css) | 164 | 관리 공통 레이아웃 |
| [static/css/dashboard.css](../../static/css/dashboard.css) | 86 | 통계 카드·지도 |
| [static/css/travel-filters.css](../../static/css/travel-filters.css) | 44 | 필터 배치 |
| [static/css/travel.css](../../static/css/travel.css) | 979 | 공통 테마·탐색기 |
| [static/css/trip-detail.css](../../static/css/trip-detail.css) | 169 | 상세 카드·편집기 |


## 보조 디렉터리

- `migrations/`의 기준본과 증분 변경, `rollback/`의 일부 역방향 SQL, `archive/`의 과거 이력을 구별한다. 적용 관계는 [DB 설계서 및 ERD](12-schema.md)에서 확인한다.
- `scripts/check_migration_readiness.sql`은 선행 점검, `compare_visit_counts.sql`은 횟수 비교, `review_travel_data.sql`과 `review_visit_mappings.sql`은 데이터 및 연결 검토용이다. `archive/once_hide_life_trip.sql`은 일회성 이력이다.
- `static/TravelProject.png`는 로고다. `static/maps/`의 GeoJSON은 지형, CSV·JSON은 매칭 키 자료다. `static/vendor/echarts-5.6.0/`에는 차트 코드와 라이선스가 있다. `docs/prototypes/` 및 증거 폴더는 실행 화면과 구별한다.
- `requirements.txt`는 앱 의존성, `.env.example`은 설정 항목 예시, `AGENTS.md`는 작업 환경 안내다.
