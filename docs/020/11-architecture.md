# 현행 아키텍처 설계서 AS-IS

분석 기준 `main` · `6da83ffb3e7c7d6300b75479462a809c9a42e7a1` · [전체 목차](00-index.md)

[구성과 기동](#구성과-기동) · [요청 경계](#요청-경계) · [화면 갱신](#화면-갱신) · [쓰기와 동시성](#쓰기와-동시성)

## 구성과 기동

단일 Flask 인스턴스가 화면과 JSON을 함께 제공한다. app.py가 db → config를 가져오면서 환경을 검사한다. config는 load_dotenv에서 interpolate=False로 값 치환을 끈다. 이후 Flask 객체, 두 018 플래그, 요청 훅, Jinja 전역과 필터, 라우트를 등록한다. DB 연결은 필요한 함수에서 연다. 별도 ORM(객체와 표를 자동 변환하는 계층) 없이 PyMySQL 커서로 SQL을 직접 실행한다.

```mermaid
flowchart LR
 B[브라우저] --> A[app.py]
 A --> J[Jinja 템플릿]
 J --> B
 B --> S[static CSS JS 지도]
 A --> D[db.py]
 D --> C[config.py]
 D --> M[(MySQL)]
 A --> V[calendar_view]
 A --> H[dashboard 또는 dashboard_018]
 A --> R[review_018]
 R --> H
 H --> P[purpose_018 등 정책]
 A --> U[trip_urls]
 U --> L[visit_details]
 A --> L
```

dashboard_page는 모드별로 같은 이름의 load_dashboard와 build_dashboard를 선택한다. dashboard_018은 dashboard의 기간·평균 함수와 purpose_018의 날짜·목적·검토 규칙을 가져온다. 반대로 review_018.load_reviews는 dashboard_018.load_dashboard로 자료를 읽은 뒤 prepare_reviews에서 후보를 구성한다. calendar_page는 조회 후 build_month에 목록을 넘긴다. 스크립트 이관은 앱 시작 과정에 포함되지 않는다.

## 요청 경계

1. review_only_018이 검토 전용 시 static·review_visits_018 이외 요청을 503으로 종료한다. reject_new_special_dates는 018 POST의 특수 날짜와 일부 링크 JSON을 선검사한다. purpose_context가 템플릿 상태 이름을 모드별로 제공한다.
2. [라우트 및 API 명세서](13-routes.md)의 함수가 정수 경로, request.args, form 또는 JSON을 검사한다. validate_region_id, parse_date, parse_optional_date, travel_filter_ids를 공유한다. travel_search는 정렬 식별자를 허용 목록에서 선택하고 검색값은 바인딩한다. SQL 조각과 값이 결합되는 지점을 구분한다.
3. get_connection은 호환 모드에서 information_schema의 이관표 및 trip_type을 확인한다. 감지 시 MigratedDatabaseError를 내고 정상 검사 뒤 rollback으로 기존 읽기 시점을 버린다. app.config와 db.py의 os.getenv는 별도 참조다.
4. DictCursor는 결과를 열 이름으로 읽게 한다. 일반 cursor는 위치로 읽는 경로도 있다. 함수별로 commit, 오류 시 rollback, finally 또는 with 종료로 연결을 닫는다. 공통 요청 단위 자동 커밋 훅은 없다.
5. page_error는 400·404·405·500 중 /api/ 외 응답에 error.html을 적용한다. API도 abort와 명시적 jsonify가 같지 않다. DB 예외를 직접 잡는 경로에서는 MigratedDatabaseError도 MySQLError 계열이므로 응답이 달라질 수 있다.

## 화면 갱신

base.html은 travel.css 다음 archive.css와 extra_styles를 불러온다. 같은 선택자라면 뒤 규칙의 영향을 확인한다. 독립 화면의 직접 참조는 [디렉터리 및 소스 파일 안내서](02-files.md) 표를 따른다.

| 소비자 | 이벤트와 데이터 경로 | 화면 결과 |
|---|---|---|
|record-dialog.js, name-check.js|목록 클릭과 대화창 submit, 입력·change·한글 조합 종료 시 중복 조회|서버 HTML 조각과 목록 재조회, 저장 시 이름 재검사|
|travel-filters.js, travel.js|후보 조회, 입력·열 클릭·조건 변경 → URL 질의|JSON items를 행과 상세로 표시|
|calendar-filters.js, dashboard.js|필터 변경 → 전용 헤더 포함 GET|부분 HTML 교체. 각각 Vary로 응답 변형을 구분하며 통계는 no-store 및 이전 요청 취소|
|dashboard-world-map.js, world-map.js|통계 표시와 지도 키·지형 로딩|로컬 ECharts로 지도 표현|
|trip-detail.js, city-period.js|카드 열기·폼 전송·회차 변경|상세 폼, 순서 JSON, 링크 목록과 버전 전송, 검증 오류 또는 재확인|

## 쓰기와 동시성

트랜잭션은 함께 확정하거나 취소할 작업 묶음이다. FOR UPDATE는 읽은 행을 변경하려는 다른 트랜잭션을 기다리게 한다. 버전 비교는 화면을 연 뒤 생긴 변경을 탐지한다. 둘은 서로 다른 시간 구간을 보호한다.

```mermaid
sequenceDiagram
 participant B as 상세 화면
 participant A as update_trip_urls
 participant M as MySQL
 B->>A: POST 목록과 버전
 A->>M: rollback 후 활성 여행 FOR UPDATE
 A->>M: load_trip_urls 정렬 조회
 alt 버전 불일치
 A->>M: rollback
 A-->>B: 409 재조회
 else 검증 실패
 A->>M: rollback
 A-->>B: 422 오류
 else 정상
 A->>M: 변경분 반영 후 commit
 A-->>B: saved=true
 end
```

- 국가명은 lock_country_names의 GET_LOCK을 최대 5초 기다리고 연결 종료로 해제한다. 도시명은 location_name_exists의 lock 분기와 저장 경로를 본다.
- 방문·순서·평가·019 저장은 활성 여행 잠금을 기준으로 읽기와 변경을 조정한다. 019는 서로 다른 여행의 빈 자식 범위에서 생길 수 있는 잠금 충돌을 피하려고 부모 잠금 뒤 목록을 읽는다.
- begin_018_write 호출 경로는 READ COMMITTED로 뒤의 읽기에서 먼저 확정된 검토 정보를 볼 수 있게 한다. lock_018_trip_destinations는 국가 후 도시, 각 ID 오름차순이다. 모든 요청이 이 격리 수준을 쓰는 것은 아니다.
- 1205 대기 초과·1213 교착 시 순서·019는 409를 반환한다. trip_detail과 trip_locations는 취소·종료 뒤 retry_notice=True로 다시 화면 처리에 들어간다. 저장 재실행과 구별한다. delete_trip_visit은 확정 여부가 불명확한 연결 오류를 별도로 안내한다.
