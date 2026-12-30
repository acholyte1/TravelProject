# 020 3-1 집계 및 동시성 테스트 보강 설계

**설계 검토 대기** · 기준 `refactor/020-02-test-transition` @ `28f860cf79a373c6d379c149ad28634258dd2554` · 작업 `refactor/020-03-coverage`

[근거와 수량](#base) · [E 집계](#e) · [G 동시성](#g) · [동기화](#sync) · [검출력](#fault) · [결정과 승인](#end) · [독립 리뷰 보완](#reviews)

<a id="base"></a>
## 1. 근거와 예상 수량

[2단계 최종 보고](02-test-transition.md)와 [기술 부채 E·G](../16-debt.md), [정책](../14-policy.md), [DB 제약](../12-schema.md), 018 설계 §3-2~3-4·AC-01~05, [018 보완 이력](../../018-review-fixes.md)을 소스와 대조했다. 018 설계 원문은 로컬 미추적 `docs/018-final-design.md`이므로 기준 커밋에 들어 있다고 간주하지 않는다. G 번호는 소유자가 이번 조사에서 제공한 원목록을 사용한다. 제품과 기존 테스트는 정적으로 검토하고 §7.1의 격리 계측 진단만 실행했다. 아래 값은 설계상 기대값이며 신규 실행 실적이나 동시성 결함 확정이 아니다.

|Python 버전별 실행군|기존|증가 제안|예상|
|---|---:|---:|---:|
|현행 018|237|E 5 + G 11|253|
|마이그레이션|22|0|22|
|과거 재현|12|0|12|
|unittest 합계|271|16|287|
|독립 Edge / 실행기 자체 검사|4종 / 5건|0|4종 / 5건|

원본 260개 목적과 추가 11회의 기존 대응은 유지한다. 아래 E 한 행당 메서드 하나, G는 G-01·02 통합 한 개와 G-03~07, 09~10, 12~14 각 한 개다. G-08은 점검, G-11은 기존 두 메서드 보강, G-13은 신규 이름 잠금 검사 외에 기존 부모 대기 검사도 보강한다. 방향·데이터별 하위 검사와 일회성 결함 주입은 회귀 수에 더하지 않는다. 신규 ID는 제안명이다.

<a id="e"></a>
## 2. E 집계

### 2.1 기존 단언과 공백

- [test_purpose_018.py](../../../tests/test_purpose_018.py) `test_purpose_priority_and_pick`은 Python 상속 3가지와 WORK 우선, 희망·빈 목록을 검사한다. [018 MySQL](../../../tests/test_018_expand_mysql.py) `test_data_backfill_views_and_life_reversion`은 이관 후 LIFE→WORK 복귀, `test_018_crud_auto_parent_pick_and_rating`은 자동 연결·희망과 실제 상태를 검사한다. 서로 다른 회차와 미연결 도시를 같은 여행에 놓고 원본 행별로 대조하는 E1, 상태 단계별 E2가 필요하다.
- [test_visit_mysql.py](../../../tests/test_visit_mysql.py) `test_live_counts_across_lists_details_and_search`, `test_dashboard_read_only_018_schema`는 화면 간 횟수와 실DB 조회를 보호한다. [독립 검토](../../../tests/test_018_independent_review.py)의 test_n1 두 건은 국가 사건을 여행별로 합친다. E3은 **같은 자료**에서 국가와 도시의 서로 다른 계산 단위를 검증한다.
- [test_dashboard_018.py](../../../tests/test_dashboard_018.py) test_ac01·02·03·05, 독립 검토 test_c1·h1·r1·r2는 확정 쌍, 열린 기간, 필터로 대표가 사라지는 경우, 연간 증거를 다룬다. [test_dashboard.py](../../../tests/test_dashboard.py) test_year_boundary_and_first_ever·test_hidden_scope_is_explicit도 유지한다. 동일 경계 예제 복제 대신 E4에서 대표 상태 전환과 최초·재방문을 함께, E5에서 숨김·삭제·희망과 SQL의 범위 차이를 검사한다.

### 2.2 독립 기대값과 실행 순서

[018 VIEW](../../../migrations/018_summary_views.sql) 두 purpose_view는 삭제된 여행을 빼고, 도시의 부모를 회차 ID·여행·기록 국가로 연결한다. [dashboard_018.load_dashboard](../../../dashboard_018.py#L13)도 이 VIEW에서 목적을 받는다. 따라서 로딩 후 Python과 SQL이 일치해도 상속 오류가 양쪽에 전파될 수 있다. [purpose_018.effective_purpose](../../../purpose_018.py#L26)는 별도 함수 검사 대상으로만 쓴다.

1. 격리 018 빈 자료에 아래 사례별 원본을 넣고 기본 테이블의 ID·날짜·연결·삭제 플래그부터 확인한다. 별도 명시가 없으면 공개, 활성, 희망 N, 기존 상태 NULL, 검토 쌍 없음, 국가 A와 소속 도시 X다. 각 사례는 초기화한다.
2. 표의 손계산 상수와 ID 집합을 테스트에 직접 적는다. 조회 결과나 제품의 rollup·first_groups·visit_events로 정답을 만들지 않는다. 기대한 행의 **키 집합, 행 수, 값**을 모두 확인해 누락과 중복을 잡는다.
3. SQL은 trip_country_purpose_view·trip_location_purpose_view, country_visit_purpose_union_view 및 country/location 각각의 visit_summary_view·visit_count_view를 직접 읽는다. Python은 원본과 수기로 지정한 행별 목적을 넣은 별도 입력으로 master_status·build_dashboard를 실행한다. E1은 effective_purpose도 별도 호출한다. 마지막으로 load_dashboard→build_dashboard의 실제 연결 결과도 동일한 범위별 상수와 비교한다. E1의 단독 상속, E2~5의 상태·횟수·필터가 각각 실패 위치를 구분한다.
4. VIEW에는 연도·재방문율 열이 없다. 같은 범위의 대표 상태·실제 횟수만 직접 비교하고 연도·최초·재방문은 Python에만 단언한다. 전체 비교 시 calendar_only=False로 숨김까지 포함한다. 날짜 미상의 Q1과 미등록 Q2는 아래 정상 데이터에서 분리한다.

### 2.3 신규 사례

|ID와 제안 메서드|사전 조건과 입력|실행 및 독립 기대값|
|---|---|---|
|E1 test_purpose_lineage|TRIP 한 건, A의 1회차 WORK, 2회차 지정 없음. 도시 행 x1~5를 서로 다른 날짜에 각각 (1회차, 없음), (1회차, LIFE), (2회차, 없음), (연결 없음, 없음), (1회차, PICK)으로 저장|국가 순서 WORK/TRIP, 도시 순서 WORK/LIFE/TRIP/TRIP/PICK. x4는 1회차 기간 안에 두어도 TRIP이다. Python에는 명시 연결된 부모 지정값만 전달한다. 1회차를 TRIP으로 바꿔 다시 읽으면 x1만 WORK→TRIP, x2·x5는 유지한다. 여행 기본값과 여행 건수 TRIP 1건은 불변이다.|
|E2 test_status_ladder|X만 pick_yn=Y, 국가 방문 없이 X에 각각 다른 여행의 PICK, TRIP, WORK, LIFE를 날짜가 겹치지 않게 순차 추가|첫 추가 전부터 도시 희망이 A로 전파된다. 추가 후 A/X 각각 (상태, 실제 수, 표시 수)는 (PICK,0,0)→(TRIP,1,1)→(WORK,2,2)→(LIFE,3,NULL). 무제한 Y는 마지막뿐이다. 역순으로 여행을 논리 삭제하면 역순 복귀, 마지막에도 X의 희망 Y 유지. 별도 대조로 기존 WORK인 X에 희망만 있으면 전체 상태 WORK, 실적 0이다.|
|E3 test_event_units|같은 해 T1 일반 여행에서 A 두 회차, X 두 번. T2 LIFE 한 여행에 국가 행 없이 X를 서로 다른 두 날 방문. 두 여행의 기간은 분리|국가와 도시 모두 여행 집합 {T1,T2}라 실제 수와 순위 count=2, 대표 LIFE. 국가 사건 2, 도시 사건 3(일반 1+두 날짜). T2 단독은 양쪽 순위 1, 사건 1/2, 재방문율 국가 0/1=0%, 도시 1/1=100%. 조회 선택이 SQL 전체 수를 바꾸지 않는다.|
|E4 test_scope_first_and_status|2022 TRIP 1월, 2023 WORK 3월과 TRIP 5월에 A/X 각각 실제 방문 한 번씩, 날짜 완전|전체 A/X 각각 WORK, 사건 3. 연간 신규 1→0, 사건 1→2, 연도별 재방문율 0→100%. 2023만 골라도 신규 0, WORK, 사건 2. 5월 여행만 고르면 TRIP, 사건 1, 신규 0. 최초는 전체의 2022년이다. 전체 연간 행과 연도 단독의 동일 지표를 각각 상수에 대조한다.|
|E5 test_visibility_and_pick|같은 해 공개 TRIP, 숨김 WORK, 삭제 LIFE, 공개 PICK 여행에 각각 A/X 기록. 실제 방문 날짜는 순서대로 분리|목적 VIEW에는 삭제분 제외 3건씩. SQL 및 숨김 포함 통계는 WORK·2, 기본 통계는 TRIP·1. 각각 재방문 분자/분모 1/1과 0/1. 숨김 WORK 단독은 숨김 포함 시 WORK·1, 기본은 실적 0. PICK만 선택하면 실제 국가·도시와 유효 사건 0, 재방문 분모 0. PICK만으로 연도나 신규 실적을 만들지 않는다.|

E3 근거는 [visit_events](../../../purpose_018.py)와 [country_events·rank](../../../dashboard_018.py#L57)다. 일반·출장은 여행 단위, 날짜 있는 LIFE는 국가에서 여행, 도시에서 관측일 단위다. 국가 기록과 도시 증거가 같은 여행에 있으면 국가를 두 번 세지 않는다. E4에서는 연도 필터와 여행 필터를 별도로 재설정한다. 선택 여행의 첫 행이 전체 최초라는 가정을 금지한다.

<a id="g"></a>
## 3. G-01~G-14 원목록과 설계

아래 V는 [test_visit_mysql.py](../../../tests/test_visit_mysql.py), M은 [test_018_expand_mysql.py](../../../tests/test_018_expand_mysql.py), C·L은 [test_countries.py](../../../tests/test_countries.py)와 [test_locations.py](../../../tests/test_locations.py)다. 표의 test_ 접두사는 기존 메서드에서 생략했다. 사전 등록은 /countries, /locations 화면의 add_country·edit_country·add_location·edit_location에 직접 POST한다. 일반 폼 성공은 302와 이동 경로, 거절은 재표시와 해당 오류 문구·입력 보존을 확인한다. 모달·상세 요청은 각 행의 응답 계약을 따른다. 200 자체를 저장 성공으로 세지 않는다.

### 3.1 사전 등록·수정

[국가](../../../app.py#L751)는 한글명이 있을 때만 연결 단위 공통 잠금 GET_LOCK을 최대 5초 요청한다. [010 제약](../../../migrations/010_add_country_name_unique.sql)은 영문과 한글에 각각 UNIQUE를 둔다. [도시](../../../app.py#L1192)는 대상 국가 행을 먼저 잠근 뒤 그 국가에서 영문끼리 또는 한글끼리 FOR UPDATE로 검사한다. 도시명 UNIQUE는 없다. 사전과 방문 기록은 서로 다른 저장 경로다.

|원번호·후보|기존 근거와 판단|신규 메서드·준비·실행|응답과 최종 DB 기대값|
|---|---|---|---|
|G-01 동일 국가명 동시 등록|C duplicate_detected_by_database_rolls_back_modal_save는 모의 오류. 실제 UNIQUE 대기 미검증|test_country_name_race 영문 하위 검사. 한글 공란, 영문 Alpha 동일, 지도 코드 없음. 두 연결의 중복 조회가 모두 비어 있음을 확인한 뒤 A INSERT 유지, B INSERT 시도 후 A 커밋|GET_LOCK 호출 0, A 성공, B 1062 처리와 국가 중복 안내. Alpha 한 행, B의 부가 값 유입 없음|
|G-02 동일 한글 국가명 동시 등록|C duplicate_keeps_modal_form_and_submitted_values는 순차 검사|위 메서드 한글 하위 검사. 영문 Alpha/Beta, 한글 동일. A 이름 잠금 후 B 요청, A 저장·연결 종료 후 B 재검사. 추가로 서로 다른 기존 두 국가를 같은 새 한글명으로 동시 수정|등록은 한 행, 수정은 승자만 변경되고 패자 원본 유지. 두 경우 모두 두 번째는 중복 안내, 최종 동일 한글명 1개. 이름 잠금 해제 확인|
|G-03 동일 국가 내 동일 도시명 동시 등록|L database_duplicate_rolls_back_add_and_edit는 실제 직렬화 증거가 아님|test_city_name_race. A국 빈 대상 이름에 영문만 동일, 한글만 동일 두 경우. 먼저 국가 잠금을 잡은 요청을 유지하고 다른 요청이 같은 행을 기다리게 한다|첫 요청 성공, 후발은 ‘선택한 국가에 이미 등록된 도시입니다.’, 해당 국가 일치 행 1개. 다른 이름 필드도 승자 값|
|G-04 서로 다른 국가에 동일 도시명 동시 등록|V different_trips_can_save_cities_concurrently는 도시 방문 저장|test_city_name_by_country. 국가 A/B에 같은 X, 각 국가 잠금 취득 직후 양쪽 합류 후 저장. 별도로 X 이외의 기존 도시를 양국에 준비|두 국가 잠금을 동시에 보유할 수 있어야 한다. 양쪽 성공, (A,X),(B,X) 각 1행. 삽입 단계 대기와 교착은 별도 기록, 재시도로 실패를 감추지 않는다|
|G-05 도시명 수정과 동일 도시명 신규 등록 간 경합|L edit_checks_name_in_destination_country_and_excludes_current_city는 단일 요청|test_city_rename_race. A국 Y→X와 X 추가를 양 순서로 실행. 하위 검사로 Y와 Z를 동시에 X로 수정|수정 선행이면 기존 ID만 X, 등록 선행이면 Y 유지와 새 X. 수정끼리는 승자만 X. 패자 중복 안내, X 항상 1개|
|G-06 도시의 소속 국가 변경과 다른 저장 요청 간 경합|V calendar_uses_country_recorded_on_city_visit는 과거 귀속만 검증|test_city_move_race. A국 X에 과거 방문을 두고 B국으로 이동과 B국 X 추가를 양 순서로 실행. B국 행 잠금부터 관찰|이동 선행이면 원 ID가 B에 있고 추가 거절. 등록 선행이면 원 ID는 A, 새 ID는 B, 이동 거절. 과거 trip_location_list의 국가 A와 도시 ID는 모두 불변|
|G-07 서로 다른 국가명 등록 시 공통 잠금 대기|C의 중복 응답만으로 공통 잠금 범위를 알 수 없음|test_country_global_lock. 영문·한글 모두 다른 두 국가. A가 이름 잠금을 보유한 동안 B가 GET_LOCK 진입. 5초 전에 A 종료. 대조군은 B 한글 공란으로 A 보유 중 B 완료|한글 입력 시 B는 A 연결 종료 뒤 취득, 둘 다 저장. 공란일 때 B는 이름 잠금 없이 저장. 공통 대기를 성능 결함으로 판정하지 않는다|
|G-14 지도 코드 중복과 국가명 중복 오류 메시지 구분|C의 1062와 test_world_map의 지도 자료 검사로 실제 중복 키 종류 구별 불가|test_country_duplicate_feedback. 유효한 지도 코드 K를 A에 부여. 등록과 수정 각각에서 ① 이름만 A와 동일·다른 코드 ② 이름 고유·코드 K를 제출. 수정 대상은 별도 B|① 이름 사전 검사, ② DB 1062와 롤백을 따로 관찰한다. [등록](../../../app.py#L849)·[수정](../../../app.py#L974) 모두 현행 ‘이미 등록된 국가입니다.’를 확인한다. K 소유자는 A 하나, 새 행 없음, B 원본 불변. 문구 차별화 요구는 별도 승인 대상|

### 3.2 방문·검토·순서·복구

|원번호·후보|기존 근거와 판단|신규 또는 보강 절차|응답과 최종 DB 기대값|
|---|---|---|---|
|G-08 기존 017 동시성 테스트의 018 환경 전환|2단계 대응표 및 V same_trip_rejects_simultaneous_duplicate/overlap, different_trips_can_save/edit 계열 4건, score_race, visit_details_race_and_rollback, edit_deadlock_rolls_back_and_preserves_input, M test_l1 두 건|유지. 018 current 명단·모드 확인 후 기존 동시성 검사를 그대로 실행. M의 같은 목적지 LIFE/WORK는 200/409와 검토 재시도, 다른 여행은 병렬 진입을 확인|동일 여행 중복·겹침 차단과 독립 여행 병렬성, 기존 점수·상세·롤백 단언 전부 필수. 과거 재현군 성공으로 대체하지 않는다|
|G-09 여행 목적 변경과 방문 목적 수정 간 경합|M m3_trip_type_change_confirmation_and_retry는 여행 단독, l1은 다른 여행의 추가|test_trip_and_visit_purpose_race. TRIP 여행에 두 국가와 각 도시를 역 ID 순으로 준비. edit_trip으로 WORK 변경과 trip_locations로 한 도시만 명시 TRIP 지정, 양 순서. 날짜 불변. 아래 잠금 순서도 기록|일반 여행 수정 302, 상세 도시 저장 200. 최종 여행 WORK, 해당 도시 명시 TRIP, 나머지 상속 WORK, 부모 연결·방문 수 보존. 검토 0. 별도 충돌 하위 검사는 아래 참조|
|G-10 중복 검토 저장과 방문 기록 삭제 간 경합|M review_fk_cascade_and_same_destination는 순차 삭제|test_review_delete_race. 같은 목적지·겹치는 날짜의 LIFE와 다른 여행 TRIP 쌍. 점수·하위 차단 없는 국가와 독립 도시를 각각 준비. review_visits_018에서 confirmed_duplicate 저장과 delete_trip_visit로 LIFE 삭제를 양 순서로 실행|검토 선행 303, 커밋 후 검토 1행을 관찰하고 삭제 200 후 연쇄 삭제 0행. 삭제 선행 200, 검토가 대상 ID를 읽고 잠금 대기했다면 재조회 409, 삭제 후 처음 조회하는 대조군은 422. 일반 방문만 남고 고아 검토·잘못된 병합 0|
|G-11 국가 방문 삭제와 하위 도시 방문 등록 간 경합|V race_delete_and_add와 country_delete_serializes_city_add·city_add_serializes_country_delete가 양방향 및 건수까지 검증|기존 2건에 키 단언만 보강. 부모 잠금 유지 중 상대 요청, 해제 후 새 연결로 부모·자식 ID, 국가·여행 일치 확인|삭제 선행 200/404, 양쪽 0행. 등록 선행 302/409, 각각 1행이며 도시의 trip_country_id가 남은 대상 회차와 일치. 미귀속·고아 0|
|G-12 도시 방문 순서 변경과 방문 기록 수정 간 경합|V city_order는 두 정렬 간 200/409, order_rollback_after_save는 015 스키마 되돌리기 검증|test_order_visit_edit_race. 같은 회차·같은 도착일 X,Y의 version을 읽고 Y,X 저장과 X의 도착일을 다음 날로 바꾸는 상세 수정을 양 순서로 실행. 출발일·부모 기간은 유효하게 준비|수정 선행 200 뒤 구버전 정렬 409, 순서 쓰기 0건. 정렬 선행 200 뒤 수정 200, X sort_order만 NULL, Y는 저장 순서 유지. 두 경우 날짜·귀속·행 수 및 새 version 확인|
|G-13 잠금 실패 이후 정상 저장 및 자원 해제|V parent_lock_timeout_rolls_back_and_preserves_add_input·edit_lock_timeout_rolls_back_and_preserves_input·edit_deadlock_rolls_back_and_preserves_input은 기존 1205/1213·입력 복원 유지|test_lock_recovery. ① 연결 A가 이름 잠금을 5초 넘게 보유, B 한글 국가 등록 ② 기존 V의 부모 행 1205 검사에 차단 해제 후 같은 입력 재저장 단언만 추가 ③ 아래 기존 중간 실패 검사 재사용. 신규 메서드는 ①만 담당|① 등록 대기 안내, 미삽입 ② 1205·rollback·기존 재시도 폼과 원본 유지 ③ 부분 변경 0. 후속 요청 각각 성공·정확히 1회 반영. 새 연결의 잠금 재취득 및 해제 확인|

**G-09 충돌 대조** — M의 prepare_review_fixture처럼 다른 여행의 동일 목적지 일반 방문과 겹치게 한다. 여행을 LIFE로 바꾸는 모달 요청이 먼저 부모를 잠그고, 도시 지정 변경은 대기한다. 검토 선택 없이 409와 후보 ID를 확인한다. 여행 변경·검토 무효화가 모두 취소된 시점에 후발을 잠시 멈춰 TRIP과 기존 검토 집합을 확인한다. 후발은 명시 WORK로 저장하여 200, 최종 TRIP/WORK와 미승인 검토 0행을 확인한다. 정상 재시도 단독 절차는 기존 M m3에 맡긴다.

<a id="sync"></a>
## 4. 실제 경합과 트랜잭션 판정

### 4.1 공통 절차

- [run_regression.private_mysql](../../../tests/run_regression.py#L29)의 임시 MySQL 9.7.0과 V의 018 준비 절차를 사용한다. 기존 초기 행은 명시적으로 재사용하거나 독립 자료로 대체해 예상 밖의 여행·사전 상태가 합산되지 않게 한다. 제품 DB 설정으로 우회하지 않는다. 서버·포트·스키마·018 모드가 격리 대상과 다르면 실패로 중단한다.
- 사례별 초기 자료를 커밋한다. 스레드마다 Flask test_client 하나와 별도 실제 연결을 사용한다. 연결 제공 함수는 스레드별로 배정하고 공유 패치를 경합 중 교체하지 않는다. 관찰 전용 C는 자동 커밋으로 매번 최신 데이터를 읽는다. A/B/C의 CONNECTION_ID는 모두 달라야 한다. 연결 ID는 드라이버에서 얻어 begin_018_write 전에 트랜잭션을 시작하지 않는다.
- V의 watch_sql·race_delete_and_add처럼 실제 execute 전후와 commit·rollback·close를 감싸고 원본을 호출한다. SQL 종류·대상 키·스레드·진입/획득/종료 순번을 남긴다. Event는 한쪽의 진행 허가 신호, Barrier는 양쪽이 도착해야 통과하는 합류점이다. 같은 잠금 뒤에 양쪽 합류점을 두지 않는다.
- A가 잠금 또는 쓰기를 끝낸 뒤 커밋 직전 정지 → B의 대상 SQL 진입 확인 → C에서 미커밋 변경이 보이지 않는지 확인 → A 해제 → B의 반환과 재조회 확인. 행 잠금은 performance_schema.data_lock_waits와 threads로 차단자·대기자 연결을 대조한다. 이름 잠금은 IS_USED_LOCK과 metadata_locks의 USER LEVEL LOCK 대기로 확인한다. 관측이 안 되면 성공 처리하지 말고 계측 조건과 순서 로그를 남긴다. 단순 지연이나 최종 응답 순서만으로 경합을 인정하지 않는다.
- G-01은 조회 직후 합류, G-04는 서로 다른 부모 잠금 직후 합류다. G-07의 빠른 해제는 대기 관찰을 2초 이내로 제한한다. G-10은 삭제 선행 중 after_lookup에서만 B가 최초 조회를 마치고 대상 잠금에 진입하도록 한다. 검토 선행이면 후발 DELETE 전 정지해 1행을 읽는다. G-11·12의 양 순서와 G-05·06·09의 승자 교대마다 초기화한다.
- 일반 신호 대기 5초, G-13 이름 잠금 결과 대기 10초, 작업별 완료 20초를 상한으로 제안한다. 실제 1205와 시험 장치 시간 초과를 구분한다. finally에서 대기 신호 해제·합류 취소, 남은 트랜잭션 취소·연결 종료, 작업 종료를 확인한다. 중단 시 격리 서버에서 기록한 시험 연결만 정리한다. 실행기 current 900초 제한 안에서 끝나는지도 확인한다.
- 양 작업 종료 후 새 연결로 관련 기본 행 전체와 VIEW를 재조회한다. 승자 필드·패자 원본·여행 및 방문 FK·점수·메모·검토 쌍·순서를 이전 스냅샷과 비교한다. 삭제된 쌍을 참조하는 검토 0, 무관한 행 차이 0, 남은 시험 트랜잭션과 이름 잠금 0을 요구한다. 실패한 INSERT의 자동 번호 공백은 부분 저장으로 세지 않는다.

### 4.2 잠금 순서와 오류 뒤 복구

|경로|확인할 순서와 경계|
|---|---|
|G-01~07|한글 국가명은 GET_LOCK→중복 검사→저장→연결 종료. COMMIT만으로 이름 잠금이 풀리지 않는다. 도시 등록·수정은 목적지 국가→동일 국가 이름 잠금 조회→쓰기 순서다. 원 소속 국가까지 잠근다고 가정하지 않는다.|
|G-09|[edit_trip](../../../app.py#L2716)과 [trip_locations](../../../app.py#L2282)는 018 쓰기의 READ COMMITTED 설정 후 여행 행을 먼저 잠근다. [lock_018_trip_destinations](../../../app.py#L1938)는 국가부터 도시 순, 종류별 ID 오름차순·중복 제거다. 여행 변경에서는 역순으로 넣은 두 국가와 두 도시가 이 순서인지, 도시 수정에서는 대상 국가 후 관련 도시인지 검사한다. 검토 무효화·수정·후보 검증까지 한 트랜잭션이다.|
|G-10·11|[delete_trip_visit](../../../app.py#L1841)은 여행→사전 대상→평점/하위 확인→삭제. [review_visits_018](../../../app.py#L292)은 대상 조회→사전 대상 잠금→후보 재조회→저장이다. 검토가 여행 잠금도 잡는다고 가정하지 않는다. 409 조기 반환은 연결 종료 후 미반영·잠금 해제로 판단한다.|
|G-12·13|[save_city_order](../../../app.py#L1631)는 여행 잠금 후 timeline_order 버전을 재계산하고 전체 그룹을 한 번에 확정한다. [도시 수정](../../../app.py#L2464)은 도착일이 달라진 행의 순서만 비운다. 기존 V test_city_order가 이미 첫 UPDATE 뒤 executemany에서 1205를 주입하고 409·원본 버전 및 순서 불변, 같은 요청 두 건의 200/409와 최종 순서를 검사한다. G-13 ③은 이를 재사용한다. 실제 잠금 대기는 별도 G-13 ②로 증명한다.|

<a id="fault"></a>
## 5. 결함 주입으로 검출력 확인

향후 구현 승인 후 정상본 통과 → 한 번에 한 조건만 변형 → 지정 단언 실패와 실행기 비정상 종료 확인 → 변형 제거 후 재통과 순으로 기록한다. 제품 파일과 VIEW 정의는 건드리지 않는다. 시험 프로세스 안에서만 호출·반환값을 일시 변경한다. 조회값 변형은 단언 검출력 증거이며 실제 VIEW 내부 결함 재현으로 보고하지 않는다.

|일시 변형|검출해야 하는 내용|
|---|---|
|E1 SQL 결과의 x4만 WORK로 변형, 별도로 Python 상속에서 도시보다 부모 우선, 마지막으로 양쪽 x4를 똑같이 WORK로 변형|각각 SQL 상수 비교, Python x2 비교, 양쪽의 독립 상수 비교 실패. 양쪽 일치만 보는 검사는 마지막 변형을 놓친다.|
|E2 WORK와 LIFE 순위 교환, E3 여행 수를 행 수로 대체하거나 도시 LIFE를 여행으로 합침|대표 상태·NULL 표시, count 2와 도시 사건 3 중 해당 단언 실패|
|E4 최초를 선택 이력으로 재산출, E5 숨김 포함 강제 또는 PICK을 실적에 합산|2023 신규 0, 기본 WORK 제외·TRIP 1, PICK 분모 0 중 해당 단언 실패|
|G-01~07 이름 잠금 호출 우회, 도시 중복 조회를 후발에서만 거짓으로 변경, 대상 국가 잠금 생략을 각각 분리|이름 잠금 및 행 잠금 순서, 중복 거절·최종 유일성 실패. UNIQUE가 막아도 잠금 누락을 검출해야 한다. G-04는 다른 국가까지 중복 처리하는 변형으로 검출|
|G-09 대상 ID 역순, G-10 검토 대상 잠금 생략, G-11 관찰한 자식 부모 키 변형, G-12 구버전 통과 유도|순서 기록, 대기 및 삭제 후 재검증, 부모 ID, 409·순서 무변경 단언 각각 실패|
|G-13 기존 test_city_order 중간 오류 직전 첫 갱신을 격리 자료에서만 조기 커밋, G-14 지도 코드 거절 문구만 시험 응답에서 교체|롤백 후 원본 비교 실패, 지도 코드 하위 검사만 실패. G-14는 현행 문구 보호 범위 확인용이다.|

단순 설정 오류·시간 초과·예상 밖 예외는 의도한 검출로 인정하지 않는다. 변형별 실패 ID, 단언의 예상/실제, 종료 코드, 원복 후 결과를 남긴다.

<a id="end"></a>
## 6. 알려진 결함, 결정 사항과 완료 기준

[Q1·Q2 추적 원장](../16-debt.md#qa-defects)의 기존 known_defect 하위 검사를 유지한다. 아래 정상값은 별도 수정 승인 후의 종결 기준이다. 현재 회귀 통과를 정상 정책 충족으로 표시하지 않는다.

|구분|재현과 현행|정상 정책과 대조군|
|---|---|---|
|Q1 test_ambiguous_cross_year_and_first_visit|연말 2023-12-28~2024-01-04 날짜 미상 방문 뒤 2024년 3월 재방문. 2024 선택 시 최초 불확실 국가/도시 1/1|선택 연도와 3월 단독 0/0, 전체와 앞 여행 단독 1/1. 선택 연도 신규는 0/0 유지|
|Q2 test_domestic_only_vs_mixed_and_unknown|국내 전용·혼합·미등록 각 1건. 국내 제외와 해외 국가 선택 시 여행 1건이나 미등록 안내 1건|국내 제외만 1, 해외 국가까지 선택하면 0, 혼합 여행까지 지정해도 0|

**소유자 결정이 필요한 경계** — 같은 사전 ID를 두 사용자가 서로 다른 유효 값으로 수정할 때 후발 덮어쓰기 허용과 충돌 거절 중 어느 쪽을 요구할지 확정되지 않았다. G-02·05는 서로 다른 ID가 같은 이름을 차지하는 경합을 다룬다. 동일 ID는 부분 혼합·무결성 위반만 공통 금지하고 승자 정책은 별도 결정 전 고정하지 않는다. G-14의 코드 전용 안내 도입 여부도 별도 결정이다. Q1·Q2의 수정 일정과 구현은 이번 승인에 포함하지 않는다. 확정 정책 밖의 새로운 차이는 원자료·기대·현행을 보고하고 기대값을 현행에 맞춰 바꾸지 않는다.

**구현 승인 후 완료 조건**

1. [regression_ids.json](../../../tests/regression_ids.json)의 current_extra에 신규 16개 전체 ID를 등록한다. 기존 원본·과거·마이그레이션 명단과 승인 기대값 27건은 유지한다. 각 표의 분기와 선후 순서마다 고유한 subTest(scenario=...)를 지정하고 scenarios에 필수 목록을 적는다. [RequiredResult](../../../tests/run_regression.py#L147)의 수집·시작·종료·성공 대조와 하위 검사 누락 검사를 사용한다. 한 방향이라도 실패하면 해당 목적 미충족이다.
2. 개별 검사부터 실행한 뒤 경합별 각 방향을 독립 초기화로 3회 이상 반복해 불안정성을 확인한다. 반복은 전체 회귀 수에 합산하지 않는다. 순서 증거·응답·최종 DB·잠금 해제와 결함 주입 결과를 모두 보관한다. 실제 제품 차이가 나오면 성공으로 재분류하지 않는다.
3. 1단계 고정 환경 Python 3.12.14와 3.14.5 각각 격리 MySQL 9.7.0, 실제 Edge에서 전체 회귀 예상 287회, 독립 4종, 자체 검사 5건 통과. 실패·오류·필수 Skip·누락·중복·잔류 연결 0건. 원본 260개 대응표와 신설 수량을 구분한다. 개인 DB 미접속과 제품·스키마 무변경을 확인한다.
4. 이번 3-1은 문서만 제출한다. 구현·전체 회귀 결과 판정·제품 수정·커밋·푸시·병합은 이번 작업에 포함하지 않는다.

<a id="reviews"></a>
## 7. 독립 리뷰 반영 기록

기준 SHA는 이 문서 상단과 같다. 아래 절에서 앞 절의 공통 절차를 구체화한다. 구현 및 전체 회귀 결과는 승인 이후 별도로 기록한다.

|항목|판정·근거|반영 위치|
|---|---|---|
|R1|수용. 계측 표의 존재만으로 대기 관계가 보인다는 보장이 없고 현재 실행기에 무제한 대기가 남아 있다.|§4.1, §7.1 실측·종료 기준|
|R2|수용. 첫 조회와 잠금 후 재조회는 다른 예외 경로다.|§3.2 G-10, §7.2 세 가지 고정 순서|
|R3|수용. 하위 검사 등록이 비면 검증을 건너뛰며 실행기에는 명단 크기 제한도 있다.|§1, §6, §7.3 ID·전파·고의 누락|
|R4|수용. 국가명과 지도 코드 중복의 현행 공통 문구는 변경 가능한 호환 조건이다.|§3.1 G-14, §5, §7.4 정책 경계|

### 7.1 R1 격리 진단 실측과 구현 시 필수 조건

**선별 진단 성공**. Windows, Python 3.12.14, PyMySQL 1.2.4에서 [private_mysql](../../../tests/run_regression.py#L29)로 일회용 MySQL 9.7.0을 기동했다. 실제 데이터 디렉터리·임의 루프백 포트·REPEATABLE-READ를 검사했다. 애플리케이션 DB는 만들거나 열지 않았다. 초기화된 서버의 mysql.help_topic 기존 기본키 한 행에 SELECT FOR UPDATE만 사용했다. 제품 테이블·DDL·데이터 쓰기, 계측 설정 변경 없이 수행했다.

|관측 항목|최종 실행에서 확인한 값과 재현 절차|
|---|---|
|활성화와 세션|@@performance_schema=1, setup_instruments의 wait/lock/metadata/sql/mdl ENABLED=YES. 서로 다른 A/B/C 연결 번호 10/11/12. 번호 자체는 실행마다 달라진다.|
|행 잠금|A가 행을 잠그고 B가 같은 키를 요청했다. C에서 data_lock_waits의 BLOCKING_THREAD_ID와 REQUESTING_THREAD_ID를 각각 threads.THREAD_ID에 연결하니 PROCESSLIST_ID 쌍은 (10,11)이었다. A 롤백 후 B가 같은 키를 얻고 B 롤백 후 대기 0건이었다.|
|이름 잠금|A와 B가 순서대로 TravelProject.country_add를 요청했다. C에서 metadata_locks의 OBJECT_TYPE='USER LEVEL LOCK', OBJECT_NAME 일치 행을 OWNER_THREAD_ID로 threads와 조인해 10 GRANTED, 11 PENDING을 함께 관측했다. IS_USED_LOCK은 A 롤백 후에도 10, A 종료 후 11, B 종료 후 NULL이었다.|
|종료|두 대기 모두 해제 후 후발이 정상 반환했다. 최종 진단 종료 코드 0, 임시 서버 종료 및 임시 디렉터리 삭제 확인. 앞선 진단의 SQL 인자 처리 오류와 닫힌 연결 중복 종료 오류는 일회성 진단 절차에서 바로잡고 새 서버로 재검증했다.|

구현 시 current 그룹의 격리 서버마다 본 검사 전 위 양성 대조를 1회 수행한다. 별도 unittest 수량에는 넣지 않는다. 버전·격리 식별, 권한, 계측, 실제 차단 관계, 인계, 해제 중 하나라도 확인하지 못하면 **환경 오류로 그룹을 중단**한다. 4초 안에 40ms 간격으로 관찰하고 관측 SQL별 읽기 제한은 남은 시간 이내로 둔다. 이름 잠금 진단은 8초 대기, 제품 요청의 5초와 구별한다. 단순히 빈 표 조회에 성공한 것으로 대체하지 않는다. 본 검사에서도 필수 대기 증거가 없으면 해당 시나리오는 오류다. 단, G-04와 G-07 공란 대조처럼 독립 진행이 목적이면 상대가 잠금을 보유한 동안의 진입·완료를 증명한다.

**실패 시 정리 설계**. [현재 코드](../../../tests/run_regression.py#L89)는 SHUTDOWN 후 30초, 강제 종료 뒤 기한 없는 wait()를 사용한다. [supervise](../../../tests/run_regression.py#L245)는 그룹 초과 시 taskkill 30초, 자식 대기 15초, 출력 스레드 10초 제한이 있다. 아래 추가 제한은 구현 승인 뒤 적용할 설계다.

1. 스레드 예외를 Future에서 즉시 회수한다. 첫 예외, 합류 실패, §4.1의 대기 초과 중 먼저 발생한 시각을 T로 기록하고 일괄 취소 신호를 세운다. 1초 안에 모든 Event를 열고 Barrier를 abort한다. 해제된 후속 요청이 정상 저장으로 진행하지 않게 취소 상태부터 확인한다. 실패 원인과 정리 오류를 모두 보존한다.
2. T+5초까지 연결 소유 워커가 미확정 거래를 rollback하고 열린 연결만 한 번 close한다. 취소 시 새 커밋 금지, 이름 잠금은 소유 연결 종료까지 확인한다. 실행 중인 연결을 다른 스레드가 함께 쓰지 않는다. 잔류 시 C에서 해당 임시 서버·시험 연결 번호가 일치하는 세션만 KILL CONNECTION한다. 제어 연결 접속·읽기·쓰기는 각 2초 이하, 전체 남은 기한을 넘기지 않는다.
3. T+10초까지 스레드 종료와 해당 세션·행 대기·이름 잠금·진행 중 거래 소멸을 재확인한다. 실행기 종료 대기를 포함해 모든 join·result에 단조 시계로 계산한 잔여 시간을 준다. 취소 불가 스레드가 있으면 자동으로 무기한 대기하는 실행 풀 종료를 피하고 부모에 실패를 알린다. 정상 정리가 가능하면 임시 서버 SHUTDOWN 대기 30초, 초과 시 해당 mysqld 강제 종료 후 최대 5초만 확인한다.
4. 부모는 그룹 시작 전에 임시 경로와 자식 프로세스 트리를 추적한다. 워커가 T+10초까지 응답하지 않거나 비정상 종료하면 즉시, 정상 정리 신호 후에도 T+45초를 넘기면 강제 정리한다. 신호 자체가 끊기면 current 그룹 900초 상한이 최후 방어선이다. 부모가 관리하는 Windows Job Object에 워커와 자손을 묶어 부모 워커가 먼저 사라져도 정리 가능하게 한다. 살아 있는 작업 PID에만 /T /F를 적용하고 실패하면 해당 작업 객체 종료로 전환한다. 트리 종료 30초, 잔류 PID 확인 15초, 출력 회수 10초, 임시 경로 정리 5초를 합쳐 **강제 정리 시작 후 최대 60초**로 제한한다. 파일 정리도 감시 가능한 별도 작업으로 제한하며 경로·PID·포트 잔류 또는 기한 초과는 오류로 종료한다. 프로세스 이름만으로 일괄 종료하지 않는다.
5. 구현 후 별도 진단에서 ① 잠금 보유 직후 워커 예외 ② B 대기 중 신호 누락으로 시간 초과 ③ 정리 신호 무시와 하위 프로세스 잔류 ④ 필수 계측 결과 누락을 각각 주입한다. 축소한 감시 기한과 실측 경과, 첫 오류, 해제·종료 신호, 자식 PID 소멸, 전용 포트 종료, 임시 폴더 삭제, 전체 비정상 종료를 확인한다. 정상 정리 시 C로 잠금 소멸을 먼저 확인하고 강제 종료 시 서버 소멸을 확인한다. 새 격리 실행 성공까지 기록한다. 이번 선별 진단은 위 오류 주입을 수행한 결과가 아니다.

### 7.2 R2 G-10의 독립 실행 순서

018 설계 §3-3·3-4는 실제 유효한 방문 쌍에 사용자 판단을 저장하는 근거다. HTTP 번호는 [review_visits_018](../../../app.py#L292)의 분기에서 정해진다. [삭제](../../../app.py#L1857)와 검토가 같은 사전 행을 잠그며 [begin_018_write](../../../app.py#L1931)의 READ COMMITTED로 잠금 후 새 조회에서 삭제 커밋을 본다. [save_review](../../../review_018.py) 호출 여부도 확인한다.

국가·도시 각각 자료를 새로 준비한다. D는 LIFE 방문 삭제, R은 해당 LIFE ID와 남는 일반 방문 ID에 대한 검토, C는 관찰자다. 신호는 실제 SQL 반환 또는 commit 반환 뒤에만 보낸다. 모든 행에서 D의 기대 응답은 200 하나이며, R의 기대 응답도 **행별로 하나만** 단언한다.

|scenario 접미사|선점 지점·신호·실행 순서|R 단일 응답과 DB 확인|
|---|---|---|
|after_lookup|D가 대상 잠금과 DELETE를 끝내고 커밋 전 deleted_uncommitted 신호에서 정지한다. R 최초 SELECT가 기존 대상 ID를 얻은 뒤 target_read를 보낸다. C가 D 차단·R 대기를 확인하고 wait_seen을 보내야 D 커밋을 허용한다. R이 잠금을 얻고 load_reviews로 재조회한다.|**409**. 첫 조회 성공, 재조회에서 LIFE ID 없음으로 312~314행의 변경 안내. save_review 호출 0, 검토 쓰기 0.|
|after_commit|D가 삭제를 커밋하고 C가 LIFE 부재를 확인한 뒤 delete_committed 신호를 준다. 그때만 R 요청을 시작한다. 최초 SELECT 결과 없음, 대상 잠금·재조회 진입 0회를 확인한다.|**422**. 307~310행의 ValueError가 316~318행에서 rollback과 찾을 수 없음 응답으로 이어진다. 검토 쓰기 0.|
|review_first|R이 대상 잠금과 검토 쓰기 후 커밋 직전 review_written을 보낸다. D의 잠금 대기를 C로 확인하고 R 커밋을 허용한다. D는 잠금 획득 직후 멈추고 C가 확정 검토 1행을 확인한 뒤 DELETE를 허용한다.|**303**. 저장 1회 후 방문 삭제로 검토 행이 연쇄 삭제된다.|

세 경우 모두 새 연결에서 대상 LIFE 0행, 기존 일반 방문 동일 ID 1행, 해당 쌍과 고아 검토 0행, 남은 일반 방문의 유효 사건 1개, 무관한 행 불변을 검사한다. 선점 신호가 빠졌다면 응답이 맞더라도 실패다.

### 7.3 R3 예정 ID와 필수 하위 검사

[regression_ids.json](../../../tests/regression_ids.json)에는 아래 전체 ID를 그대로 사용한다. [VisitMySQLTest](../../../tests/test_visit_mysql.py#L31)의 018 격리 준비를 사용하고 각 메서드의 하위 검사는 표의 공백으로 구분한 이름을 각각 한 번만 실행한다. 첫 16행은 current_extra에 추가하고 마지막 4행은 current의 원래 ID를 유지한다. 20행 모두 scenarios의 키로 등록한다. 같은 이름도 다른 메서드에 속하면 별개다.

|목적|등록할 전체 ID|필수 scenario 집합|
|---|---|---|
|E1|`test_visit_mysql.VisitMySQLTest.test_purpose_lineage`|`original parent_changed`|
|E2|`test_visit_mysql.VisitMySQLTest.test_status_ladder`|`child_pick add_pick add_trip add_work add_life remove_life remove_work remove_trip remove_pick legacy_work`|
|E3|`test_visit_mysql.VisitMySQLTest.test_event_units`|`all_trips life_only`|
|E4|`test_visit_mysql.VisitMySQLTest.test_scope_first_and_status`|`all_years year_2022 year_2023 may_only`|
|E5|`test_visit_mysql.VisitMySQLTest.test_visibility_and_pick`|`all_active visible_only hidden_included hidden_excluded pick_only`|
|G-01·02|`test_visit_mysql.VisitMySQLTest.test_country_name_race`|`g01_add_en g02_add_ko g02_edit_ko`|
|G-03|`test_visit_mysql.VisitMySQLTest.test_city_name_race`|`same_en same_ko`|
|G-04|`test_visit_mysql.VisitMySQLTest.test_city_name_by_country`|`different_countries`|
|G-05|`test_visit_mysql.VisitMySQLTest.test_city_rename_race`|`rename_first add_first edit_pair`|
|G-06|`test_visit_mysql.VisitMySQLTest.test_city_move_race`|`move_first add_first`|
|G-07|`test_visit_mysql.VisitMySQLTest.test_country_global_lock`|`with_ko without_ko`|
|G-09|`test_visit_mysql.VisitMySQLTest.test_trip_and_visit_purpose_race`|`trip_first visit_first review_rollback`|
|G-10|`test_visit_mysql.VisitMySQLTest.test_review_delete_race`|`country_after_lookup country_after_commit country_review_first location_after_lookup location_after_commit location_review_first`|
|G-12|`test_visit_mysql.VisitMySQLTest.test_order_visit_edit_race`|`order_first edit_first`|
|G-13 신규|`test_visit_mysql.VisitMySQLTest.test_lock_recovery`|`name_timeout_retry`|
|G-14|`test_visit_mysql.VisitMySQLTest.test_country_duplicate_feedback`|`add_name add_map edit_name edit_map`|
|G-11 기존|`test_visit_mysql.VisitMySQLTest.test_country_delete_serializes_city_add`|`delete_first_keys`|
|G-11 기존|`test_visit_mysql.VisitMySQLTest.test_city_add_serializes_country_delete`|`add_first_keys`|
|G-13 기존|`test_visit_mysql.VisitMySQLTest.test_parent_lock_timeout_rolls_back_and_preserves_add_input`|`country_timeout_retry city_timeout_retry`|
|G-13 기존|`test_visit_mysql.VisitMySQLTest.test_city_order`|`partial_rollback retry_pair`|

- G-01의 영문 등록, G-02의 한글 등록과 수정은 별도 자료와 세 개의 성공 신호가 필요하다. 하나의 공통 성공 신호로 대신할 수 없다. E1의 각 단계는 x1~5와 두 부모를 모두 비교한다. G-10의 두 종류와 세 순서를 교차한 6개 하위 검사는 §7.2를 따른다.
- G-08은 2단계 current에 등록된 §3.2의 기존 메서드를 그대로 사용한다. G-11은 기존 2개에 키 확인을 추가한다. G-13은 이름 잠금만 신설하고 기존 부모 대기 검사의 두 종류에 재저장을 보강한다. test_city_order는 기존 중간 실패·동일 버전 재시도 단언에 추적 이름만 붙인다. 기존 검사나 최초 원본 ID를 교체하지 않는다.
- 신규 메서드의 하위 검사 52개와 기존 메서드의 6개는 별도 실행 횟수가 아니다. [main](../../../tests/run_regression.py#L291)의 명단 길이 검사는 구현 때 [234,21,5,4,7,3,1,8]에서 **[234,21,5,4,7,19,1,28]**로 함께 갱신해야 한다. 기존 scenarios 8키와 새 20키는 겹치지 않는다. 현재 소스 수집은 234+21+19+1=275, 현행 253과 이관 22에 과거 별도 12를 더해 287회다.
- [RequiredResult.addSubTest·verify](../../../tests/run_regression.py#L147)는 성공한 subTest의 scenario만 모은다. 실패·오류는 상위 결과에 남고 Skip과 예상 실패도 거절한다. 시작·완료·성공 ID와 필수 하위 이름을 exact의 빈도 비교로 확인한다. 중첩 시 외부 scenario가 안쪽에 상속되어 중복 기록될 수 있으므로 각 이름은 한 단계에서만 사용하고 검사 묶음 안에서는 일반 단언을 사용한다.
- **등록부 자체의 공백**도 막는다. 현행 verify는 wanted가 빈 목록이면 대조하지 않는다. main의 길이 검사만으로는 키 바꿔치기나 배열 축소를 잡지 못하며 단일 그룹 실행은 길이 검사 전에 분기한다. 구현 시 위 승인표에서 별도로 고정한 ID·필수 이름 집합과 JSON의 대응을 전체 및 단독 current 실행 직전에 비교한다. JSON에서 기대 목록을 다시 생성하지 않는다. 누락·빈 배열·대체·중복을 거절하고 기존 특수 검사와 역사 실행의 예외 처리는 유지한다.
- [run_methods](../../../tests/run_regression.py#L187) 수집과 verify의 예외는 워커 성공 표식 전 실패로 이어진다. [completed·supervise](../../../tests/run_regression.py#L241)는 종료 코드 0과 유일한 COMPLETE 표식을 요구하고 전체 main은 성공 그룹 명단을 대조한다. [기존 자체 검사](../../../tests/check_regression_runner.py#L26)의 모의 누락·실패·Skip 외에 구현 후 실제 그룹에서 g02_edit_ko 한 개만 생략하고 G-01이 성공해도 전체가 실패하는지 확인한다. 별도 실행으로 location_after_lookup 단언 실패, city_timeout_retry 하위 Skip, JSON 키 삭제·빈 배열·이름 축소를 각각 주입한다. 해당 ID·실패 이유, current 성공 표식 부재와 전체 종료 코드 비정상을 확인한다. 실행 전 명단 거절은 워커 미기동을 증거로 남긴다. 정상 복원 후 필수 집합 전부 일치가 필요하다.

### 7.4 R4 현행 호환 가드와 동일 ID 수정

G-14의 add_name·edit_name과 add_map·edit_map 문구 단언 및 §5의 응답 변형은 **현행 호환 가드**다. 현재 두 경로가 같은 문구를 내는 동작의 변경을 감시한다. 지도 코드 전용 문구가 승인되면 add_map·edit_map 기대 문구와 주입 시 대체할 문구, §3.1과 §5를 함께 갱신한다. 그때는 구 문구로 되돌리는 변형을 검출한다. 이름 중복 문구와 키별 원인 구분, 1062 롤백·원본 보존은 유지한다.

동일 사전 ID 수정은 소스 조사 결과 [edit_country](../../../app.py#L888)가 한글명 입력 시 공통 이름 잠금을 잡고 [국가 갱신](../../../app.py#L940)은 country_id만 조건으로 사용한다. [edit_location](../../../app.py#L1359)은 먼저 현재 값을 읽고 제출 대상 국가를 잠근 뒤 자기 ID를 제외해 검사하며 [도시 갱신](../../../app.py#L1427)은 location_id만 조건으로 사용한다. 양쪽 모두 요청 당시 버전·기존 값 일치 조건이 없다. 이름 충돌이나 다른 오류 없이 두 갱신이 성공하면 나중에 적용된 UPDATE가 앞서 저장한 같은 필드를 덮을 수 있다. 이는 코드에서 도출한 가능성이며 실제 두 요청의 성공 순서나 덮어쓰기 허용 정책을 확정한 결과가 아니다. 서로 다른 ID의 이름 경합과 구분하고 정책 변경은 별도 승인까지 보류한다.

### 7.5 구현 완료 증빙

Q1·Q2는 §6의 미해결 상태를 유지한다. 구현 완료 보고서에는 **두 Python 버전별 실제 전체 회귀 로그와 결함 주입 로그를 첨부**한다. 재현 명령, SHA와 환경, 그룹·원본·실행 수, 필수 scenario 명단, Edge 4종·자체 검사 5건, §5 및 R1~R4의 정상/주입/복원별 종료 코드·실패 단언, 잠금 순서와 정리 시간·잔류 확인을 포함한다. 민감 정보는 제거한다. 요약 수치만 있거나 로그가 빠지면 완료로 승인하지 않는다.
