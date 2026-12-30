# 020 3단계 집계·동시성 검증 결과

[020 목차](../00-index.md) · [승인 설계와 리뷰 R1~R4](03-coverage-plan.md#reviews) · [2단계 기준](02-test-transition.md) · [Q1·Q2 추적](../16-debt.md#qa-defects)

- 기준 브랜치 `refactor/020-02-test-transition`, 기준 SHA `28f860cf79a373c6d379c149ad28634258dd2554`
- 작업 브랜치 `refactor/020-03-coverage`. 구현 및 자체 검증 결과를 승인받아 독립 QA 대상으로 고정한다. 독립 QA와 단계 최종 승인은 별도로 진행한다.
- 신규 16개와 기존 보강 4개의 하위 검사 58개를 관리한다. 기존 260개 검증 목적과 [기존 추가 11회](02-test-transition.md#independent-qa), 승인 기대값 변경 27건을 유지한다. 마이그레이션·구형 재현 명단은 변경하지 않았다.

## 1. 3-2 집계 검증

[coverage_metrics.py](../../../tests/coverage_metrics.py)의 MetricCoverage를 기존 VisitMySQLTest가 상속한다. 같은 자료를 ① 직접 VIEW 조회 ② 방문 목적을 손으로 기입한 Python 입력 ③ load_dashboard가 읽은 실제 데이터로 구분했다. ②와 ③에 각각 build_dashboard를 적용해 상수와 비교한다. effective_purpose는 검증 대상이다. DB에서 얻은 답을 Python의 정답으로 복사하지 않는다. 아래 기대값과 [설계 §2.3](03-coverage-plan.md#e)을 함께 참조한다.

|검사|독립 기대값의 근거|
|---|---|
|E1|국가 1회차 WORK, 2회차 여행 기본 TRIP. 도시 다섯 행은 WORK·LIFE·TRIP·TRIP·PICK이다. 연결 없는 네 번째 행은 1회차 기간 안에 있어도 TRIP이다. 1회차를 TRIP으로 바꾸면 첫 도시만 바뀌며 여행은 1건이다.|
|E2|도시 희망을 국가에 반영한다. 희망만 남으면 0, 일반·출장·LIFE 추가 때 실적 1·2·3, 표시 1·2·NULL이다. 마지막 실제 증거부터 제거하면 역순으로 돌아온다. 실적 없는 기존 WORK는 희망보다 우선한다.|
|E3|T1 일반 두 행은 여행 한 건이다. T2 LIFE 두 날짜는 국가 한 사건·도시 두 사건이다. 전체 순위 횟수는 양쪽 2, 사건은 2/3이다. T2만 선택하면 재방문율은 0%/100%다.|
|E4|최초 2022년 1건, 2023년 추가 두 건이므로 연도별 신규 1/0, 유효 사건 1/2, 재방문율 0%/100%다. 5월 여행만 보아도 최초 연도가 바뀌지 않는다.|
|E5|공개 TRIP과 숨김 WORK만 실적이다. 삭제 LIFE와 PICK을 빼면 전체 WORK 2, 기본 TRIP 1이다. 숨김 제외 단독 및 PICK 단독은 유효 사건과 재방문 분모가 모두 0이다.|

## 2. 3-3 실제 경합과 무결성

[coverage_races.py](../../../tests/coverage_races.py)와 [coverage_locks.py](../../../tests/coverage_locks.py)는 요청마다 별도 Flask 클라이언트와 연결을 쓴다. 관찰자 연결에서 대기를 확인한 뒤 선행 요청을 해제한다. 응답 이후 다른 연결에서 기본 행, 부모 키, 검토·방문 잔존, 순서·날짜·목적 등 해당 사례의 결과를 확인한다. 동시 저장의 승자를 우연에 맡기지 않는다.

|범위|실행 증거와 판정|
|---|---|
|G-01·02|한글 공란에서는 동시 영문 등록이 실제 UNIQUE 제약으로 1062와 롤백을 유발했다. 한글 중복은 공통 이름 잠금에서 대기한 뒤 후발이 거절됐다. 별도 ID의 동시 수정도 같은 한글명은 한 행만 남았다.|
|G-03~06|같은 국가의 등록·변경은 국가 잠금 다음 도시명 검사를 거쳤고 대상 이름은 한 행만 남았다. 다른 국가에서는 두 부모 잠금을 함께 보유한 다음 삽입을 순서대로 진행했다. 두 INSERT의 완전 동시 실행까지 주장하지 않는다. 도시 이동 후 과거 방문 국가와 도시 ID를 확인했다.|
|G-07|한글명이 있으면 공통 잠금 보유자와 대기자를 관측했다. 공란 대조는 선행 GET_LOCK 직후, INSERT 전에 멈춰 후발 완료 시점에도 같은 연결이 이름 잠금을 보유하는지 확인했다. 이미 INSERT한 경우 다른 인덱스 대기가 섞여 이름 잠금만 분리하기 어렵다.|
|G-08·11|기존 018 동시성 명단 유지. 삭제와 도시 등록 양방향에서 기존 상태 코드·건수에 실제 행 대기, 남은 trip_id·country_id·trip_country_id 비교를 추가했다.|
|G-09|부모 여행을 먼저 잠그고 국가→도시, 종류별 ID 오름차순으로 접근하는지 확인했다. 여행 WORK와 도시 TRIP의 양 순서에 더해 LIFE 변경 409에서 후보 country:1:3, 취소 직후 원본, 후발 WORK 저장을 확인했다.|
|G-10|국가와 도시 각각 최초 조회 후 대기→삭제 커밋→재조회는 409, 삭제 커밋 후 최초 조회는 422, 검토 선행은 303이다. 삭제는 모두 200이다. 마지막 경우 검토 1행을 중간에 확인했다. 끝에는 일반 방문만 남고 검토 0행, 유효 사건 1개다.|
|G-12|편집 선행 시 옛 버전 정렬 409와 순서 쓰기 0건, 정렬 선행 시 양쪽 200과 날짜가 달라진 행만 순서 초기화를 검사했다.|
|G-13|GET_LOCK 5초 만료와 부모 행 대기 1205 후 새 요청의 단 한 번 저장을 확인했다. 기존 city_order의 첫 UPDATE 후 예외와 재시도 단언도 유지했다.|
|G-14|등록·수정 각각 이름 중복은 사전 검사, 지도 코드 중복은 DB 1062와 롤백을 확인했다. 양쪽 ‘이미 등록된 국가입니다.’는 현행 호환 가드다. 전용 문구가 승인되면 add_map·edit_map과 주입 문구도 함께 갱신한다.|

[45회 반복 기록](03-logs/repeat.log)은 신규 G 11개와 기존 4개를 세 번 실행한 결과다. [추가 6회](03-logs/repeat-lock.log)는 G-10의 실제 대기 테이블과 G-13의 행 대기 관측을 추가한 뒤 해당 두 메서드를 세 번씩 반복했다. 전체 회귀 건수에는 더하지 않는다.

**관측을 보완한 이유**. 영문 UNIQUE 경합에서 data_lock_waits의 두 스레드 번호가 같아도 차단 거래와 요청 거래 번호는 달랐다. 이때는 innodb_trx의 거래별 소유 연결을 대조한다. G-10의 사전 잠금을 제거하는 변형에서는 검토 INSERT가 FK를 기다리며 겉으로는 대기가 관측됐다. 대기 상대만 확인하면 이 경우를 구분할 수 없었다. 따라서 data_locks의 실제 대상도 country_list 또는 location_list인지 확인한다. 이 두 관찰은 테스트와 진단 방법의 보완 근거다.

## 3. 3-4 등록 및 누락 검증

표의 전체 ID는 [regression_ids.json](../../../tests/regression_ids.json)과 [독립 필수 명단](../../../tests/coverage_contract.py)에 등록했다. 첫 16행은 current_extra 신규, 마지막 4행은 기존 current를 유지한다. 각 이름은 해당 메서드에서 정확히 한 번 성공해야 한다.

|목적|전체 ID|필수 하위 시나리오|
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

신규 52개와 보강 6개는 실행 횟수와 구분한다. current_extra는 3→19, scenarios는 8→28키다. 현재 소스 수집은 275개다. [실행기](../../../tests/run_regression.py)가 전체·단독 current·current 워커 진입 때 필수 명단을 확인한다. JSON 중복 키부터 거부하며, 누락·빈 목록·축소·중복·교체를 검사한다. RequiredResult는 수집·시작·종료·성공과 하위 시나리오를 대조한다. Skip이나 예상 실패도 통과시키지 않는다. 정상 종료 코드와 유일한 완료 표식이 모두 있어야 그룹 성공이다.

[worker_guard.py](../../../tests/worker_guard.py)에서 Windows 작업 객체에 회귀 워커를 등록한 뒤 시작 신호를 보낸다. 작업 객체는 자손 프로세스를 함께 추적한다. 그룹 한도는 900/300/240/900초다. Pair 오류는 취소 신호와 Event 해제, 소유 연결 정리, 필요 시 시험 연결 종료를 거친다. 부모가 중단 신호를 받으면 남은 시간을 최대 10초로 제한한다. 시간 초과 시 taskkill 최대 25초, 작업 객체 종료 확인 15초, 워커 대기 4초, 출력 10초, 폴더 정리 5초를 사용한다. 정상 서버 종료 대기 30초, 강제 종료 후 5초다. 제한 시간 초과나 미정리는 성공으로 처리하지 않는다.

## 4. 3-5 결함 주입 및 복구

[check_coverage_faults.py](../../../tests/check_coverage_faults.py)는 테스트 모듈을 임시 폴더에 복사하여 한 번에 한 조건만 바꾼다. 새 격리 서버에서 해당 메서드와 RequiredResult를 실행한다. 특정 실패 근거가 로그에 존재하고 성공 표식이 없으며 부모가 그룹 실패를 반환해야 검출로 인정한다. 정상 복원은 원본 작업 트리 전체 회귀로 확인한다. 전체 287회를 변형마다 실행한 것으로 계산하지 않는다.

|대상|주입·검출 내용|
|---|---|
|필수 명단 6종|키 삭제·빈 배열·축소·중복·다른 이름 대체·메서드 삭제를 시작 전 거부했다. 자체 검사에는 JSON 키 중복 거절도 포함한다.|
|E 8종|E1은 SQL 관찰값 변경, Python 부모 우선, 양쪽 x4를 동일 WORK로 변경한 세 경우다. 양쪽 값이 같아도 수기 TRIP과 달라 실패한다. E2 대표 우선순위, E3 행 수와 여행 수 혼동·도시 LIFE 합산, E4 선택 이력을 최초로 간주, E5 숨김 강제 포함도 검출했다.|
|G 및 하위 검사 12종|G-02 한글 수정 누락·이름 잠금 우회, 도시 중복 허용·국가 범위 무시·대상 잠금 제거, 국가 ID 역순, 검토 잠금 생략·409 대신 422, 부모 키 변경, 구버전 성공 처리, 도시 재저장 Skip, 첫 UPDATE 조기 커밋을 검출했다.|
|G-14 1종|지도 코드 중복 응답만 교체해 공통 문구 단언이 실패하는지 확인했다.|
|실행·정리 4종|워커 예외, 신호 누락 시간 초과, 계측 조건 불충족, 자손을 남긴 워커 강제 종료를 검출했다. 서버 포트와 작업 폴더를 확인하고 강제 종료 시 자손 PID 소멸을 추가 확인했다.|

위 25종은 24개 선택 검사와 강제 종료 한 건이다. 아래 로그에서 같은 주입을 반복한 항목과 등록부 검사 반복은 한 번만 센다. SQL 결과·런타임 값·응답·관찰 기록을 바꾸는 항목은 검증 코드의 검출력 증거이며 제품 자체를 수정했다는 뜻은 아니다. 특히 G-09는 관측 순서를 바꾸었고 G-12는 낡은 버전 응답을 성공으로 바꾸었다. G-10은 실제 검토 잠금 호출을 시험 프로세스 안에서 생략했다.

- Python 3.12.14 — [집계](03-logs/fault0.log), [사전·검토와 강제 종료](03-logs/fault1.log), [삭제·순서·오류 복구·실행기](03-logs/fault2.log), [도시 잠금 재확인](03-logs/g05.log)
- Python 3.14.5 — [실행기와 검토](03-logs/fault314.log), [집계·기타 경합](03-logs/fault314-extra.log)
- 강제 종료 시험에서 샌드박스의 taskkill은 종료 코드 1을 반환했다. Windows 작업 객체 종료로 전환해 active=0, 별도 하위 PID 소멸, 포트 종료, 임시 경로 삭제를 확인했다. 첫 시험의 보조 명령 오류 문구는 로그에서 종료 코드로 요약했다.

## 5. 3-6 전체 회귀

[1단계 고정 환경](01-environment.md)의 기존 격리 가상환경 두 개와 잠금 파일 기반 Node 모듈을 재사용했다. 각 환경에서 pip check 성공, Node.js 24.24.0, JS Playwright 1.62.1, Microsoft Edge 159.0.4402.78, 전용 MySQL 9.7.0을 확인했다. 각 가상환경의 python을 가리키는 셸에서 아래 명령을 사용한다. 선별 주입은 인수에 사례명을 나열하면 해당 사례만 실행한다.

```powershell
python -V
python -B -u -X utf8 tests/check_regression_runner.py
python -B -u -X utf8 tests/check_coverage_faults.py
python -B -u -X utf8 tests/run_regression.py --mode 018-full
```

### 전체 회귀의 실행 환경 차이

|구분|첫 실행 실패|최종 재실행 통과|
|---|---|---|
|Windows 실행 환경|샌드박스 안의 긴 패키지별 임시 경로 아래에 워커 폴더를 생성했다.|샌드박스 밖의 일반 Windows 사용자 임시 경로 아래에 워커 폴더를 생성했다.|
|격리 MySQL 9.7.0|방문 삭제 등 테스트의 테이블을 준비하면서 1030/68 오류가 발생했다. 해당 요청을 검사하기 전이었다.|각 그룹의 임시 서버에서 테이블 준비부터 회귀 실행·종료까지 완료했다.|
|실제 Edge|임시 프로필의 캐시 경로에서 파일명 길이 초과(0xCE)를 기록하고 브라우저가 종료됐다.|임시 프로필로 기동해 독립 4종의 화면 너비별 완료 표식을 확인했다.|

두 실행에서 같은 Python 가상환경·고정 패키지·테스트 코드와 실행기 옵션을 사용했다. 서버는 매번 새로 만들었다. 샌드박스 제한과 임시 경로가 함께 달라졌으므로 MySQL 오류의 원인을 경로 길이로 단정할 수 없다. 독립 QA에서는 일반 Windows 임시 경로에서 실행하고 실패 시 임시 경로와 최초 오류를 함께 확인한다. 아래 표와 전체 로그는 정상 재실행 기준이다. 일부 DB 오류 문구는 연결 실패·복구를 의도적으로 검증하는 기존 테스트에서 발생하므로 unittest 결과와 그룹 완료 표식으로 판정한다.

|환경|현행|이관|과거|전체|Edge|자체 검사|필수 하위|실패·오류·Skip·누락|
|---|---:|---:|---:|---:|---:|---:|---:|---|
|[3.12.14](03-logs/full312.log)|253|22|12|287|4종|[5건](03-logs/self312.log)|52+6|0·0·0·0|
|[3.14.5](03-logs/full314.log)|253|22|12|287|4종|[5건](03-logs/self314.log)|52+6|0·0·0·0|

실제 브라우저 4종은 city-period(1280), detail-close(1440·390·320), calendar-filters와 travel-filters(각 1280·375·320)다. 숫자는 화면 너비(px)다. 3.12.14 전체 로그에서 G-10의 차단→대기 연결 번호는 국가 1090→1091과 1110→1111, 도시 1121→1122와 1141→1142였다. 명시적인 대상 테이블 관측 4회와 삭제 커밋 후 최초 조회 2회를 구분한다. 연결 번호는 재실행마다 달라진다. 두 버전의 SCENARIOS 출력과 설계 §7.3의 이름을 메서드별 빈도까지 대조했다. 로그에서 개인 경로·임시 포트 등은 가렸다.

## 6. 변경 파일·잔여 위험·QA 인계

|파일|범위|
|---|---|
|[test_visit_mysql.py](../../../tests/test_visit_mysql.py)|기존 클래스에 두 검증 묶음 연결, G-11·13의 원래 단언 보존 및 추가 확인|
|[coverage_metrics.py](../../../tests/coverage_metrics.py) · [coverage_races.py](../../../tests/coverage_races.py)|신규 E 5개·G 11개|
|[coverage_locks.py](../../../tests/coverage_locks.py)|필수 계측 사전 검사, 실제 연결의 SQL 경계 동기화·대기 확인·취소|
|[regression_ids.json](../../../tests/regression_ids.json) · [coverage_contract.py](../../../tests/coverage_contract.py)|실행 명단과 독립 승인 목록|
|[run_regression.py](../../../tests/run_regression.py) · [worker_guard.py](../../../tests/worker_guard.py)|계측·누락 검사, 서버 및 Windows 프로세스 수명 제한|
|[check_regression_runner.py](../../../tests/check_regression_runner.py) · [check_coverage_faults.py](../../../tests/check_coverage_faults.py)|기존 자체 검사 5건 안에 명단·전파 확인 추가, 별도 격리 주입 진단|
|[승인 설계](03-coverage-plan.md) · [결과](03-coverage.md) · [목차](../00-index.md) · 03-logs/|승인 설계서와 결과 및 근거 로그를 함께 포함|

- [Q1·Q2](../16-debt.md#qa-defects)는 미해결 제품 결함이다. 현행 재현 성공을 정상 정책 충족으로 해석하지 않는다. 동일 사전 ID의 동시 수정은 버전 조건이 없어 먼저 저장한 필드를 덮을 가능성이 있다. 별도 정책 승인 전까지 변경하지 않는다.
- 관측은 지정된 Windows/MySQL 버전과 격리 서버 권한에 의존한다. 시험하지 않은 다른 순서나 서버 부하에서도 모든 경합이 안전하다는 결론은 내리지 않는다. 강제 종료를 포함한 독립 QA에서는 종료 코드, 대상 테이블, 연결 소멸을 함께 검토한다.
- 전용 임시 데이터 디렉터리와 임의 포트 검증 후 격리 연결만 사용한다. 과거 버전은 기존 기준본 아카이브의 별도 실행을 유지한다. 제품 파일·마이그레이션·개인 DB를 변경하지 않았고 개인 DB를 열어 상태를 대조하지 않았다. 독립 QA용 커밋·푸시는 작업 브랜치에 한정한다. main 병합과 4단계 작업은 수행하지 않았다.
