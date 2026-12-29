# 소스 코드 수정 가이드

분석 기준 `main` · `6da83ffb3e7c7d6300b75479462a809c9a42e7a1` · [전체 목차](00-index.md)

[작업 전](#작업-전) · [화면 수정](#화면-수정) · [데이터 수정](#데이터-수정) · [테스트 추가](#테스트-추가)

## 작업 전

아래는 이후 승인된 작업을 위한 읽기 예제다. 변경 전 격리 환경에서 같은 입력으로 응답과 재조회 값을 기록한다. 화면 문구와 프로그램이 사용하는 name, id, data 속성을 구분한다. [디렉터리 및 소스 파일 안내서](02-files.md)와 [라우트 및 API 명세서](13-routes.md)을 함께 연다.

## 화면 수정

| 연습 | 찾는 위치와 변경 지점 | 영향과 검증 |
|---|---|---|
|버튼 이름|templates/trips/_detail.html 15행에서 trip_detail로 이동하는 링크의 ‘여행 상세’ 글자만 찾는다. href와 trip_id는 유지한다.|여행 요약 창과 연결 여행에서 열어 같은 번호로 이동하는지 확인한다. tests/test_trips.py 및 텍스트 선택자도 검색한다.|
|안내 문구|templates/trips/_form.html의 달력 체크 설명을 찾는다. calendar_visibility와 dashboard_page의 calendar_only 기본값을 대조한다.|추가·수정 양쪽과 통계 기본 필터를 확인한다. 체크 해제 후 목록 유지, 달력 제외, 통계 필터 해제 시 복귀를 본다.|
|CSS 스타일|static/css/trip-detail.css의 .td-trip-links와 .td-ordering 규칙을 찾는다. trip_detail이 그린 요소를 개발자 도구의 Styles에서 임시 조정한다.|320·390px와 넓은 화면에서 긴 링크 줄바꿈, 순서 편집 중 버튼 숨김, 키보드 초점을 확인한다. trip-urls-edge.cjs와 city-order-edge.cjs 참조.|

## 데이터 수정

- **입력 필드 추가**. 예를 들어 여행 메모를 참고해 선택 입력을 하나 더 둔다면 templates/trips/_form.html의 trip_memo부터 찾는다. app.py의 add_trip·edit_trip에서 읽기, 길이 검사, 오류 시 form_data 복원, INSERT와 UPDATE의 자리표시자 순서를 추적한다. 조회와 trips/_info.html 등 출력 소비처도 찾는다. 새 저장 열이 필요하면 별도 스키마 승인 대상이다. tests/test_trips.py에서 미입력·한글·초과·수정 후 재열기와 기존 행을 확인한다.
- **검색 조건 변경**. templates/travel.html → static/js/travel.js의 loadResults → app.py의 travel_search에서 min_score를 따라간다. 하한 포함 여부를 바꾸면 동점과 미평가 결과가 달라진다. tests/test_travel.py의 test_score_filters_bind_inclusive_bounds_and_combine에서 하한·상한 일치, 역전 400, 정렬 후 조건 유지까지 본다.
- **DB 조회 결과 변경**. 예를 들어 탐색 결과에 표시할 국가명 규칙은 travel_search의 국가·도시 두 SELECT와 별칭을 함께 본다. SQL 값은 %s와 매개변수로 전달하고 정렬 이름은 허용 목록으로 제한한다. static/js/travel.js와 test_travel_search_returns_unified_items에서 한글명 공백, 영문 대체, 중복 없는 total을 확인한다. 공용 뷰 변경이면 관리 목록도 비교한다.
- **방문 횟수 오류 분석**. [DB 구조 및 데이터 흐름 이해 가이드](04-data.md)의 두 회차 사례를 tests/test_visit_count_views.py와 test_018_expand_mysql.py에서 각각 대조한다. migrations/013_visit_count_views.sql과 018_summary_views.sql의 DISTINCT 대상, travel_search의 조인, dashboard_018.rank를 순서대로 확인한다. 같은 여행의 링크가 두 개여도 횟수가 늘지 않는지, 삭제 후 0인지 본다.

## 테스트 추가

`tests/test_travel.py`의 기존 클래스에서 test_reject_invalid_detail_filters와 같은 클라이언트 준비 방식을 쓴다. 예를 들어 `GET /api/travel/search?min_score=11`은 400과 error 키가 기대값이다. 새 test_ 메서드에 정상 경계 10과 초과 11을 분리하고 초과 시 DB 조회가 없었는지도 모의 객체로 확인한다. 성공 경계에는 기존 정상 결과 모의를 재사용한다. [자동화 테스트 이해 및 실행 가이드](06-testing.md)의 양 모드에서 새 메서드가 발견되고 기존 성공·실패·건너뜀 건수가 어떻게 변했는지 비교한다.
