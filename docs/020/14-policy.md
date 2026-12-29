# 비즈니스 정책 정의서

분석 기준 `main` · `6da83ffb3e7c7d6300b75479462a809c9a42e7a1` · [전체 목차](00-index.md)

[사전과 방문](#사전과-방문) · [집계 기준](#집계-기준) · [연도와 검토](#연도와-검토) · [평가와 링크](#평가와-링크)

## 사전과 방문

- app.py의 country_name_exists와 location_name_exists는 영문끼리 또는 한글끼리 대조하고 수정 대상은 제외한다. 국가는 전체, 도시는 국가 안에서 검사한다. 한글 표시명이 비면 영문으로 대체하는 조회가 있다. 국가·도시 자체 삭제 라우트는 없다.
- add_trip·edit_trip은 여행명 공백과 100자 초과, 역전 기간을 검사한다. 구 모드와 018 TRIP·WORK는 시작과 종료가 필요하다. LIFE·PICK은 날짜 누락을 허용한다. calculate_stayed_day는 종료일에서 시작일을 뺀 일수다. 당일은 0, 한쪽 누락은 NULL이다. 달력은 양끝 날짜를 표시한다.
- visit_period_conflicts는 비교할 날짜 네 개 중 누락이 있으면 충돌로 확정하지 않는다. 완전 동일 기간은 충돌이다. 끝과 시작이 맞닿는 경우는 허용하고 내부의 당일 방문은 충돌이다. 다른 입력 검증은 별도로 적용된다.
- group_trip_cities는 방문 당시 country_id를 쓴다. 구 모드는 단일 회차면 그 회차, 여러 회차면 완전히 포함하는 한 회차만 선택한다. 018은 조회 행에 trip_country_id 키가 있으면 명시 일치만 인정한다. NULL은 미확정이다. 입력 시 auto의 classify_parent와 조회 시 묶기를 구분한다.
- timeline_order는 도착일이 있고 국가 불일치가 없는 같은 경로·같은 날짜의 두 도시 이상을 묶는다. 버전에는 회차와 날짜·순서·귀속이 들어가며 점수만 바꿔도 정렬이 무효가 되지는 않는다.

## 집계 기준

| 질문 | 017 호환 | 018 |
|---|---|---|
|무슨 목적인가|사전 TRIP/STAY/WANT와 무제한 표시|도시 지정 → 연결 국가 지정 → 여행 기본값. 국가는 국가 지정 → 여행 기본값|
|대표 상태는 무엇인가|사전 상태|실제 증거 LIFE > WORK > TRIP. 없으면 기존 WORK/TRIP을 우선 보존하고 희망 또는 PICK 증거를 반영한다. 국가에는 도시 희망도 반영한다.|
|관리 횟수는 얼마인가|013 국가·도시 각각 자신의 방문표에서 활성 여행 ID 중복 제거|018 TRIP/WORK/LIFE만 센다. 국가에는 도시 방문의 기록 국가도 합친 뒤 여행 ID 중복 제거|
|무제한은 어떻게 보이나|물리 unlimited_visit_yn=Y|대표 LIFE에서 Y 파생. 두 모드 모두 표시 visit_count는 NULL이고 actual_visit_count는 따로 유지|
|통계의 재방문은 무엇인가|dashboard.revisit_count는 일반 여행과 해당 기간 밖의 서로 다른 무기한 방문 날짜를 센다. 유한 순위 기준으로 재방문율 계산|purpose_018.visit_events는 일반·출장을 여행별로, 날짜 있는 LIFE를 국가는 여행별, 도시는 관측 날짜별로 센다. 유한·무제한 중 사건이 있는 목적지에서 2회 이상 비율 계산|

dashboard_018.rank의 count는 해당 범위의 서로 다른 여행 수이고 revisit_events는 재방문 판정용 사건 수다. 예를 들어 한 LIFE 여행에서 같은 도시를 서로 다른 두 날짜에 별도 회차로 기록하고 중복 억제가 없다면 count는 1, revisit_events는 2다. 지도 map_rows는 국가 순위 count를 사용한다.

횟수 뷰는 달력 공개와 중복 검토 결정을 읽지 않는다. 탐색기에서 여행 조건은 해당 목적지의 존재 여부를 거른다. 표시 평균과 횟수는 전체 활성 여행 뷰에서 가져온다. 도시 필터가 상위 국가도 선택할 때는 현재 location_list.country_id를 참조한다. 달력·통계 후보의 기록 국가와 차이가 날 수 있다.

## 연도와 검토

- 017 dashboard.open_ended는 종료일 date.max를 구분한다. 018 reject_new_special_dates는 9999-12-31 신규 입력을 거부하고 safe_date는 이 값을 미상으로 본다. normalize_visit은 LIFE에 여행 연도를 자동 부여하지 않는다. 일반 방문 시작일이 없을 때 추정 범위가 한 해 안이면 해당 연도를 추론한다. first_groups는 최초 가능 범위가 단일 연도인지와 정확한 날짜인지 구분한다.
- review_candidates는 동일 장소·국가에서 서로 다른 여행의 LIFE와 TRIP/WORK를 비교한다. 미상 경계는 후보 판정에서 열어 둔다. 관측 구간 포함은 C, 그 외 겹칠 가능성은 B, 기존 결정이 있지만 분리된 경우는 D다. 겹칠 수 없는 기존 중복은 미검토로 재판정한다.
- confirmed_independent는 별개로 유지한다. confirmed_duplicate도 두 행을 지우지 않는다. duplicate_ids와 visit_events가 공통 관측 연도와 필터 안의 대표 방문을 확인해 LIFE 중복 반영을 제한한다. 예를 들어 LIFE 관측이 2023년에만 있고 일반 방문이 2024년에만 있으면 열린 종료만으로 2024년 LIFE 방문을 만들지 않는다.
- dashboard_page는 기본 calendar_only=1이다. dashboard.build_dashboard와 dashboard_018.build_dashboard는 영문명을 trim·소문자 정규화한 korea republic 기준으로 국내 제외를 판별한다. 018은 상태별 장소 수와 목적별 장소 수를 별도 계산하므로 복수 목적의 합이 고유 장소 수와 다를 수 있다.
- calendar_view.build_month는 2000년을 월 길이 기준으로 하고 실제 연도의 유효 날짜만 투영한다. 비공개 및 PICK 여행을 제외한다. 일반 여행의 기간이 불완전하면 incomplete에 더한다. LIFE는 날짜가 있는 실제 방문 구간에만 표시한다. 018 방문 한쪽 날짜만 있으면 그 하루를 사용한다.

## 평가와 링크

- score_visit은 여행·회차와 target_id를 다시 확인한다. 방문별 1~10 정수 하나이며 cancel은 행 삭제다. 018 PICK에 신규 저장할 수 없다. 014 뷰는 활성 여행의 평가 행을 평균 내고 목적 조건은 없다. format_average_score는 소수 첫째 자리 반올림(절반 올림), 미평가는 대시다. 탐색기 범위는 표시 반올림 전 평균 기준이고 평균 정렬 시 미평가는 양방향 모두 뒤다.
- 대상 변경은 confirm_score_removal·confirm_city_change에서 평가 및 상세 손실을 확인한다. 응답 confirm_score·confirm_change와 재전송 confirmed_score·confirmed_change를 구별한다. 방문 삭제는 평가와 도시 상세 버전, 국가 삭제는 연결·미확정 도시까지 검사한다.
- visit_details.validate_link는 공백 정리 후 제목 최대 150자, HTTP/HTTPS 주소 최대 2048자와 호스트 형식, platform(blog/instagram/youtube/map/other)을 검사한다. 기존 ID는 같은 소유자 목록에서 한 번만 쓸 수 있다. 도시 메모는 UTF-8 65,535바이트 이내이며 NUL 금지다. 명시적 링크 날짜는 방문 양끝이 있고 그 범위 안이어야 한다. 기간 변경 시 기존 날짜가 범위를 벗어나면 유지하지 않는다.
- 019 save_trip_urls는 새 항목 삽입, 바뀐 값만 수정, 누락 ID 삭제, 배열 순서 0부터 기록한다. 016과 달리 방문 날짜를 저장하지 않는다. [019 검증 기록](../019-trip-urls.md)의 multipart urls 500,000/500,001바이트 경계는 해당 환경의 필드 제한이다. 전체 본문 크기나 링크 개수 제한으로 해석하지 않는다.

관련 자료는 [DB 설계서 및 ERD](12-schema.md), [라우트 및 API 명세서](13-routes.md), [자동화 테스트 현황 및 명세서](15-tests.md)다.
