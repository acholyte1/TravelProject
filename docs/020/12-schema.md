# DB 설계서 및 ERD

분석 기준 `main` · `6da83ffb3e7c7d6300b75479462a809c9a42e7a1` · [전체 목차](00-index.md)

[범위와 단계](#범위와-단계) · [관계도](#관계도) · [표와 키](#표와-키) · [인덱스](#인덱스) · [뷰 계보](#뷰-계보) · [이관과 복구 경계](#이관과-복구-경계)

## 범위와 단계

[기준 DDL](../../migrations/baseline_009.sql) 8개 표에서 016 도시 링크, 019 여행 링크를 더하면 10개다. 018 준비 완료 시 상태표와 검토표 2개가 추가되어 019 포함 13개다. 뷰는 017 호환 구조에서 5개, 018 적용 후 10개다. 아래 목록은 파일 정의의 합집합이며 실서버 카탈로그를 읽은 결과가 아니다.

## 관계도

```mermaid
erDiagram
 region_list o|--o{ country_list : "소속"
 region_list o|--o{ location_list : "소속"
 country_list ||--o{ location_list : "현재 국가"
 trip_list ||--o{ trip_country_list : "국가 회차"
 country_list ||--o{ trip_country_list : "대상"
 trip_list ||--o{ trip_location_list : "도시 회차"
 country_list ||--o{ trip_location_list : "기록 국가"
 location_list ||--o{ trip_location_list : "대상"
 trip_country_list o|--o{ trip_location_list : "018 선택 부모"
 trip_country_list ||--o| trip_country_score : "평가"
 trip_location_list ||--o| trip_location_score : "평가"
 trip_location_list ||--o{ trip_location_url : "016 링크"
 trip_list ||--o{ trip_url : "019 링크"
 trip_country_list ||--o{ trip_country_review : "018 양쪽 방문"
 trip_location_list ||--o{ trip_location_review : "018 양쪽 방문"
```

원은 선택, 세로선은 하나, 갈래는 여럿이다. 검토표의 두 FK를 한 선에 요약했다. migration_018_state는 독립 표다.

## 표와 키

PK는 기본키, FK는 참조 대상, UNIQUE는 중복 금지, CHECK는 행 값 조건이다. 기본 정수 PK 중 region_id는 직접 지정하며 아래 장소·여행·방문·점수·링크 PK는 자동 증가한다. FK는 별도 언급이 없으면 부모 삭제를 전파하지 않는다.

| 표와 PK | 주요 열과 의미 | FK 및 제약 |
|---|---|---|
|region_list · region_id|region_name, region_name_ko 대륙명 각 100자|두 이름 필수|
|country_list · country_id|country_name 필수, country_name_ko 선택 각 100자, visit_status|region_id 선택 FK, 010 두 이름 각각 UNIQUE, 018 map_code ASCII 3자 이내 UNIQUE 및 pick_yn|
|location_list · location_id|location_name 필수, location_name_ko 선택 각 100자, visit_status|country_id 필수, region_id 선택 FK. 이름 UNIQUE 없음. 018 pick_yn|
|trip_list · trip_id|trip_name 100자, trip_memo TEXT, in_date/out_date, stayed_day, 018 trip_type|011 is_deleted 필수 기본 0 및 0/1, 012 calendar_visible_yn 필수 기본 Y 및 이진 Y/N|
|trip_country_list · trip_country_id|in_date/out_date, stayed_day, 018 visit_purpose|trip_id, country_id 필수 FK. 동일 여행·국가 재방문 가능|
|trip_location_list · trip_location_id|location_in/location_out, stayed_day, 015 sort_order 선택 unsigned, 016 memo TEXT, 018 visit_purpose|trip_id, country_id, location_id 필수 FK. 018 trip_country_id 선택 복합 참조|
|trip_country_score · country_score_id|country_score 정수|trip_country_id 필수 UNIQUE FK|
|trip_location_score · location_score_id|location_score 정수|trip_location_id 필수 UNIQUE FK|
|trip_location_url · trip_location_url_id|도시 링크, visit_date 선택|trip_location_id 필수 FK|
|trip_url · trip_url_id|여행 공통 링크, 날짜 열 없음|trip_id 필수 FK|
|trip_country_review · (life_visit_id, ordinary_visit_id)|국가 방문 쌍, state, updated_at|양쪽 방문 번호·각 trip 번호·공통 country_id로 각각 참조|
|trip_location_review · 같은 복합 PK|도시 방문 쌍, state, updated_at|국가 검토와 같은 구성에 location_id 추가|
|migration_018_state · stage|data 단계 완료 표식|stage VARCHAR(32), 앱의 이관 감지에도 표 존재 사용|

- 사전 두 표의 009 CHECK는 unlimited_visit_yn이 Y이면 visit_count NULL, N이면 0 이상 비NULL을 요구한다. 018 확장 시 visit_status ENUM에 WORK/LIFE/PICK을 더하고 pick_yn 기본 N을 둔다. trip_type·visit_purpose는 TRIP/WORK/LIFE/PICK 중 하나 또는 NULL이다. 앱 필수 조건과 열 허용 조건은 구별한다.
- 014 두 점수는 필수 1~10 CHECK, 방문 삭제 CASCADE다. 두 URL 표는 title VARCHAR(150) 선택, url VARCHAR(2048) 필수, platform 기본 other, sort_order 기본 0과 created_at·updated_at을 둔다. FK 삭제·갱신 CASCADE다. 여행 논리 삭제는 이 물리 삭제 규칙을 발동하지 않는다.
- 검토 state는 unreviewed 기본, confirmed_duplicate, confirmed_independent다. 양쪽 방문 FK는 삭제 CASCADE, 갱신 RESTRICT다. 도시의 국가 회차 참조는 삭제·갱신 RESTRICT다.

## 인덱스

기준본 KEY는 country_list(region_id), location_list(country_id)와 (region_id), trip_country_list(country_id)와 (trip_id), trip_location_list(country_id), (location_id), (trip_id)다. 각 괄호는 별도 인덱스다. 점수의 기존 FK 인덱스는 014에서 방문 UNIQUE로 대체한다. PK와 위 UNIQUE도 인덱스다.

| 추가 명시 인덱스 | 열 순서 |
|---|---|
|idx_visit_url_order|trip_location_id, sort_order, trip_location_url_id|
|idx_trip_url_order|trip_id, sort_order, trip_url_id|
|uq_018_map_code|map_code|
|uq_018_country_parent|trip_country_id, trip_id, country_id|
|uq_018_location_review_parent|trip_location_id, trip_id, country_id, location_id|

018의 마지막 두 UNIQUE는 복합 FK의 참조 기준이다. 같은 도시 회차 번호라도 다른 여행·국가로 연결하는 것을 제한한다. FK 때문에 엔진이 추가 생성할 수 있는 인덱스의 실제 이름·실행 계획은 미확인이다.

## 뷰 계보

| VIEW | 원천과 의미 |
|---|---|
|country_region_view|009 국가와 대륙 LEFT JOIN, 018 국가 횟수 뷰의 대표 상태와 표시 횟수 사용|
|country_visit_count_view|013 활성 국가 방문의 여행 수, 018 country_visit_summary_view 기반 호환 출력|
|location_visit_count_view|013 활성 도시 방문의 여행 수, 018 location_visit_summary_view 기반 호환 출력|
|country_score_view|014 활성 국가 평가 AVG와 COUNT를 전체 국가에 연결|
|location_score_view|014 활성 도시 평가 AVG와 COUNT를 전체 도시에 연결|
|trip_country_purpose_view|018 활성 국가 방문 목적 또는 여행 목적|
|trip_location_purpose_view|018 활성 도시 방문 → 연결 국가 방문 → 여행 목적|
|country_visit_purpose_union_view|두 목적 뷰의 여행·국가·목적 UNION ALL|
|location_visit_summary_view|도시별 실제 여행 수·대표 상태·희망|
|country_visit_summary_view|합친 목적에서 국가별 실제 여행 수·대표 상태와 하위 도시 희망 반영|

## 이관과 복구 경계

1. migrations/archive/000~009는 과거 이력이다. baseline_009 → 010 이름 → 011 삭제 → 012 달력 → [013 횟수](../../migrations/013_visit_count_views.sql) → [014 평가](../../migrations/014_visit_scores.sql) → 015 순서 → [016 도시 상세](../../migrations/016_visit_details.sql)가 공통 경로다. 017은 독립 DDL이 없다. [019 여행 링크](../../migrations/019_trip_url.sql)는 trip_list에 의존하며 018 전용 열을 요구하지 않는다.
2. [018 제어](../../scripts/migrate_018.py)의 prepare는 migrate_018_expand.apply_expand → migrate_018_data.migrate_data → backfill_city_parents → create_review_tables → [뷰 교체](../../migrations/018_summary_views.sql) → gate 순이다. 명시한 LIFE 대상은 종료일·체류일을 비우고 WORK 대상을 분류한다. STAY는 WORK로, WANT는 PICK과 희망 표시로 변환한다.
3. gate는 복합 FK, 미변환·특수 날짜, 귀속 불일치, 목적이 모호한 도시, 기존 무제한 차이와 미검토 쌍 등을 검사한다. block이 있으면 전환 불가(종료 2)다. 경고와 차단, 개별 승인된 차이를 나눠 본다.
4. contract는 독립 검증 확인과 게이트를 거쳐 종속 뷰를 확인하고 기존 무제한 CHECK와 물리 unlimited_visit_yn을 제거한다. prepare·contract는 오프라인 확인과 백업 파일을 요구한다. 파일 존재만으로 복원 성공을 보장하지 않는다.
5. rollback/에는 012~016 및 019 역방향 SQL이 있다. 010·011은 원문 복구 주석을 참조한다. 018은 플래그 하나로 이전 구조가 복원되지 않는다. DDL 중간 실패와 링크 표 제거의 데이터 손실 가능성을 고려해 별도 복원 검증이 필요하다. 저장·삭제 사례는 [DB 구조 및 데이터 흐름 이해 가이드](04-data.md), 잠금은 [현행 아키텍처 설계서 AS-IS](11-architecture.md) 참조.
