# 020 3단계 집계·동시성 검증 결과

**[3단계 최종 승인·종료](#final-approval) · 클로의 2차 독립 QA 결과 수용 · Q1·Q2·Q3 미해결**

[독립 QA 보완 R5~R11과 재검증 결과](#qa-followup) · [미해결 Q3](../16-debt.md#q3)

[020 목차](../00-index.md) · [승인 설계와 리뷰 R1~R4](03-coverage-plan.md#reviews) · [2단계 기준](02-test-transition.md) · [Q1·Q2 추적](../16-debt.md#qa-defects)

- 기준 브랜치 `refactor/020-02-test-transition`, 기준 SHA `28f860cf79a373c6d379c149ad28634258dd2554`
- 작업 브랜치 `refactor/020-03-coverage`. §1~6은 최초 독립 QA 인계 시점의 기록이다.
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

<a id="qa-followup"></a>
## 7. 독립 QA 보완 R5~R11

기준 `refactor/020-03-coverage` @ `79caa729b2a57408a5b011b59f4bd1c9d915194d`. 보완 결과는 §7, 최종 판정은 [§8](#final-approval)에 기록한다.

### 7.1 R5 거래 소유자 관측

- [기존 3.12](03-logs/qa-baseline312.log)·[기존 3.14](03-logs/qa-baseline314.log)에서 선행 INSERT를 커밋 직전에 멈추고 후발 요청만 0.3초 늦추면 40ms 폴링이 양쪽 모두 기존 4초 안에 소유자를 못 찾아 실패했다. 첫 중복 조회로 이미 거래 상태를 읽은 직후가 문제였다.
- [동일 요청의 3.12 관찰](03-logs/qa-cache312.log)·[3.14 관찰](03-logs/qa-cache314.log)에서 대기 중 두 거래 번호가 서로 달랐지만 data_lock_waits의 스레드 번호는 둘 다 93이었다. 40ms마다 읽은 innodb_trx는 약 0.75초까지 선행 연결 16만 보였다. 두 거래를 그대로 둔 채 조회를 150ms 쉬자 선행 16·후발 17이 동시에 보였다. 암묵적 인덱스 잠금에서 스레드만으로 소유자를 구별하지 못하는 상황과 거래 캐시의 갱신 지연이 겹쳤다. 측정한 150ms는 적용 간격이며 캐시의 고정 만료 시간으로 일반화하지 않는다.
- [observe](../../../tests/coverage_locks.py)는 일반 행 대기에서만 검사 간격을 150ms로 조정했다. 대기 상한은 유지했고 요청 재실행은 없다. 같은 경로의 G-03·05·06·09·11·12·13 부모 행과 사전 계측도 영향을 받는다. G-02·07·13 이름 잠금 및 G-10의 대상 테이블 지정 경로는 innodb_trx 대체 조회를 쓰지 않아 40ms를 유지한다. G-04의 두 INSERT는 별도 동기화다.
- [선별 실행기](../../../tests/check_qa_coverage.py)는 각 시도마다 새 이름을 쓰고 실제 중복 등록 응답 302/200, 후발 1062·rollback, 최종 한 행까지 확인한다. 각 Python에서 기본 30/30과 후발 0.3초 지연 30/30, 합계 120회다. 반복 중 실패하면 즉시 실패한다. 별도 `--cache`는 위 관측 비교만 실행한다. [3.12 기록](03-logs/qa-qa_coverage-312.log) · [3.14 기록](03-logs/qa-qa_coverage-314.log)

### 7.2 R6·R7 도시 동시 등록과 Q3

[기존 G-04](../../../tests/coverage_races.py)의 different_countries는 서로 다른 국가 행을 함께 잠근 뒤 INSERT는 한쪽씩 진행한다. 추가한 두 경우에는 중복 확인을 완료한 실제 두 요청을 **INSERT 직전**에 멈춘다. C가 두 연결의 location_list 레코드 잠금을 확인하고 같은 Event로 양쪽을 해제한다. Flask의 예외 전파만 운영 응답 방식으로 설정해 실제 HTTP를 검사한다. 일반 회귀는 교착 발생 자체를 요구하지 않는다.

|자료|정상 정책|이번 선별 결과와 판정|
|---|---|---|
|insert_empty, 기존 최대 국가 키 다음의 빈 국가 두 개|두 요청 모두 302, 국가별 한 행|각 환경 3/3, 합계 6회에 걸쳐 두 연결 모두 fk_location_country의 마지막 경계에 X 잠금을 보유했다. 한쪽 INSERT가 1213으로 취소되어 500, 다른 쪽은 302였다. 성공 국가 한 행, 실패 국가 0행으로 확인했다.|
|insert_populated, 각 국가에 기존 도시 하나|두 요청 모두 302, 기존 행 보존|각 환경 3/3, 합계 6회에 걸쳐 302 두 건과 신규 두 행을 확인했다.|

빈 국가에서 양쪽의 잠금 구간이 겹치면 서로의 삽입이 막힐 수 있다. [add_location](../../../app.py#L1231)은 중복 키 오류를 처리하지만 1213 OperationalError는 HTTP 500이 된다. 실패 사용자의 도시 등록이 반영되지 않는다. 어느 요청이 피해 거래인지는 고정하지 않는다. **Q3 재현은 정상 정책 충족이 아니다.** 예외 분기는 빈 국가에서만, 한 연결의 실제 오류 목록이 정확히 [1213]이고 그 요청만 500·커밋 없음·저장 0행일 때만 인정한다. 다른 쪽의 커밋 1회, 기존 행 전체 불변도 필수다. MySQL 자동 취소를 확인한 것이며 제품이 명시적 rollback을 수행했다고 간주하지 않는다. 예상 밖 500이나 양쪽 실패는 회귀 실패다. [선별 E·G 실행](03-logs/qa-multi.log)

### 7.3 R8·R11 프로세스 중단과 정리

- [worker_guard.py](../../../tests/worker_guard.py)는 줄 전체가 지정 중단 문구이거나 unittest 상세 출력 직후 같은 문구가 붙은 경우만 인식한다. 설명 문장 속 문자열은 무시한다. 그룹 상한 35초인 시험에서 두 형식 모두 신호 감지 뒤 약 11초에 종료됐다. 일반 로그와 정상 완료는 성공했고, 완료 표식이 있어도 종료 코드 17은 실패했다.
- [실제 Windows 진단](../../../tests/check_qa_guard.py)에서 venv 실행 후 자식이 먼저 시작되도록 순서를 고정했다. 그 뒤 런처를 작업 객체에 등록하자 두 버전에서 모두 자식의 IsProcessInJob 결과가 거짓이었다. 가능성을 재현한 실험이며 자연 발생률을 측정한 것은 아니다.
- 이제 기본 Python을 -I -S로 실행하고 작업 객체 등록 완료 신호 후에만 가상환경을 시작한다. 기존 방식처럼 이미 시작한 venv 안에서 기다리면 런처가 먼저 자식을 만드는 구간을 보호하지 못한다. 강제 종료 시 taskkill 실패 후 작업 객체의 활성 수 0, 인터프리터와 중첩 런처·자식 종료, 작업 폴더 삭제를 확인했다. 종료 뒤 핸들이 열리는 경우에도 Windows 대기 신호로 실제 종료를 구분한다. [3.12 진단](03-logs/qa-qa_guard-312.log) · [3.14 진단](03-logs/qa-qa_guard-314.log)

### 7.4 R9·R10 수량 및 기대값 변경

|대상|이전|보완 후|
|---|---:|---:|
|원본 목적 / 전체 실행|260 / 287|260 / 287|
|3단계 신규 16개 메서드의 하위 검사|52|55|
|3단계 기존 4개 메서드의 하위 검사|6|6|
|이전 단계의 필수 메서드 8개|18|18|
|JSON 필수 메서드 / 하위 이름 합계|28 / 76|28 / 79|

- [독립 명단](../../../tests/coverage_contract.py)은 기존 8개도 메서드별로 이름·빈도를 고정한다. [등록부](../../../tests/regression_ids.json)에서 한 키라도 비우거나 일부 삭제하면 전체와 단독 current·migration 진입 때 거절한다. [자체 검사](../../../tests/check_regression_runner.py)에서 8개 각각 빈 배열과 부분 삭제 16가지, 임시 복사본의 country_edit_preserves_unlimited에서 실제 N 실행 누락을 따로 검증했다. 기존 자동 생성 2개 메서드의 VIEW·목적 조합 16개를 더하면 전체 로그의 SCENARIOS 출력은 30개 메서드, 하위 이름 95개다.
- test_city_name_by_country에 insert_empty·insert_populated, [test_event_units](../../../tests/coverage_metrics.py)에 distinct_destinations를 추가했다. 58개 기존 이름은 유지한다. E3의 국가 A에는 X의 T1 일반 두 행과 T2 LIFE 두 날짜, Z의 같은 T1 한 행이 있다. B에는 Y의 T3 WORK 한 행만 있다. 수기 (여행 수, 사건 수)는 국가 A(2,2), B(1,1), 도시 X(2,3), Y(1,1), Z(1,1)이다. 재방문 분자/분모는 1/2와 1/3, 2024 신규 국가/도시 1/2, 2025는 1/1이다. B 선택 시 B/Y만 남는다. SQL의 대상별 표시값과 상수, 별도 Python 자료와 실DB 로딩 결과를 각각 검사한다.

### 7.5 주입 유형과 검출 증거

클로가 제공한 것은 결함 유형 명칭이다. 원본 변형 코드나 스크립트를 제공받지 않았으므로 아래 M01~M12는 **같은 검증 목적에 맞춘 독립 변형**이다. [check_qa_mutations.py](../../../tests/check_qa_mutations.py)가 임시 파일 한 개만 바꾸고 새 프로세스와 일회용 서버로 선택 메서드를 실행한다. VIEW는 임시 SQL에서 격리 스키마에만 만들고 Python 변형은 실제 import 경로를 확인한다. 비정상 종료 외에 예상 단언·오류와 1건 실행을 확인한다. 단순 기동 오류나 일반 시간 초과는 검출로 인정하지 않는다.

|분류|변형|검출 근거|
|---|---|---|
|제품 VIEW M01~04|LIFE 우선순위 하향, 부모 상속 제거, 도시 희망 전파 제거, 논리 삭제 필터 무시|WORK/LIFE 역전, x1 TRIP/WORK 불일치, 국가 PICK 누락, 삭제 행 혼입|
|제품 Python M05|최초 후보를 선택 범위에서만 계산|2023 신규 1과 기대 0 불일치|
|제품 Python M06·07|공통 이름 잠금 무력화, 도시 저장의 국가 FOR UPDATE 제거|이름 대기 관측 실패, 도시 검사 전 국가 잠금 순서 실패|
|제품 Python M08·09|검토 또는 삭제의 대상 잠금 각각 생략|두 변형 모두 지정한 대상 테이블 대기 관계가 사라짐|
|제품 Python M10·11|대상 ID 내림차순, 도시 순서 버전 비교 생략|오름차순 단언 실패, 구버전 요청이 409 대신 400|
|제품 Python M12|018 쓰기 격리를 REPEATABLE READ로 변경|삭제 후 오래된 후보를 사용해 검토 저장 중 FK 1452 발생. 오류를 통과로 처리하지 않음|
|추가 제품 변형 R10|VIEW에서 도시 1의 집계를 모두에 연결, Python 순위에서 대상 1의 방문을 재사용|distinct_destinations가 각각 검출. Y·Z까지 LIFE로 오염되거나 대상별 사건 수가 틀어짐|
|테스트 단언 R7|오류 번호를 1205로 바꾸거나 최종 조회에 가짜 행 추가|1213 한정 조건 및 최종 DB 행 일치 단언 실패|
|실행기 R9|기존 국가 수정 테스트에서 N 입력 반복을 제거|실제 N 실행 누락을 RequiredResult가 검출|

[독립 변형 3.12](03-logs/qa-qa_mutations-312.log) · [3.14](03-logs/qa-qa_mutations-314.log) · [G-04 단언 3.12](03-logs/qa-g04-injection312.log) · [3.14](03-logs/qa-g04-injection314.log)

기존 25종도 두 버전에서 모두 재검증했다. 아래 구분은 주입 위치에 따른 분류이며 위 독립 변형과 합쳐 고유 제품 결함 수로 해석하지 않는다.

|기존 25종의 주입 위치|수|로그 식별자|
|---|---:|---|
|격리 요청의 실제 동작 변형|6|G02-bypass, G03-duplicate, G04-scope, G05-lock, G10-lock, G13-partial|
|계산 입력·관찰값·응답을 바꿔 단언 검증|12|E 8종, G09-order, G11-key, G12-stale, G14-message|
|실행 누락·실패·Skip 및 자원 정리|7|G01-02-missing, G10-failure, G13-skip, worker-error, worker-timeout, instrumentation, force|

G10-failure는 후발 상태값을 바꿔 실제 하위 검사 실패 전파를 확인했다. 별도 등록 오류 6종(delete, empty, shrink, duplicate, replace, method)까지 모두 거절했다. [기존 주입 3.12](03-logs/qa-coverage_faults-312.log) · [3.14](03-logs/qa-coverage_faults-314.log)

### 7.6 최종 실행과 인계

이번에도 §5의 일반 Windows 임시 경로, 고정 가상환경, 실제 Edge 및 격리 MySQL 9.7.0을 사용했다. 단독 진단은 별도 일회용 서버 또는 프로세스만 사용한다. 로그에 보이는 Q3의 1213·HTTP 500은 재현 분기의 기록이다. 회귀 실패 0건이 Q3 종결을 뜻하지 않는다.

|Python과 전체 로그|현행|이관|과거|전체|실제 Edge|자체 검사|실패·오류·Skip·누락|
|---|---:|---:|---:|---:|---:|---:|---|
|[3.12.14](03-logs/qa-full312.log)|253|22|12|287|4종|[5건](03-logs/qa-self312.log)|0·0·0·0|
|[3.14.5](03-logs/qa-full314.log)|253|22|12|287|4종|[5건](03-logs/qa-self314.log)|0·0·0·0|

기존 §5 명령에 더해 아래를 각 가상환경에서 실행한다. [격리 임시 서버](../../../tests/run_regression.py)와 [프로세스 감시](../../../tests/worker_guard.py) 외 제품 설정이나 개인 DB는 사용하지 않는다. 기준 로그는 보존하고 이번 실행은 qa- 접두사로 구분했다. 사용자 경로·임시 서버 포트와 계정 표시는 가렸다.

```powershell
python -B -u -X utf8 tests/check_qa_coverage.py --cache
python -B -u -X utf8 tests/check_qa_coverage.py
python -B -u -X utf8 tests/check_qa_guard.py
python -B -u -X utf8 tests/check_qa_mutations.py
```

2차 독립 QA 인계 전 두 환경의 기존 로그를 대조했다. 환경별 287회(253+22+12)에 포함된 메서드에서 3단계 필수 하위 검사 61개(55+6)가 각각 한 번씩 성공했다. G-01 반복 120회는 별도 선별 진단이다. R11의 등록 전 자식 생성과 보완 후 강제 종료 증빙은 §7.3, 클로가 제시한 유형에 대응하는 독립 변형은 §7.5에 기록했다.

2차 QA 인계 당시에는 최종 승인을 보류했다. 제품 소스·DB 스키마·개인 데이터는 변경하지 않았다.

<a id="final-approval"></a>
## 8. 2차 독립 QA 결과와 3단계 종료

검토 기준은 `refactor/020-03-coverage`의 `d188412f3a4cdb690214675c7413c2388cea95af`다. 프로젝트 소유자가 클로의 2차 독립 QA 결과를 수용해 3단계를 최종 승인했다. 아래 판정은 승인 범위와 §7의 검증 근거를 연결한 것이다.

|항목|최종 판정|승인 근거|
|---|---|---|
|R5|충족|거래 조회 간격을 150ms로 조정하고 제한 시간은 유지했다. Python별 기본 30회와 후발 0.3초 지연 30회로 총 120회 통과했다.|
|R6|등록 완료|Q3의 교착 조건과 피해 거래 취소, HTTP 500을 기록했다. 제품 수정은 남아 있다.|
|R7|충족|직렬 등록 검증을 유지하고 빈 국가와 기존 도시가 있는 국가의 동시 INSERT 결과를 응답과 저장 행으로 구분했다.|
|R8|충족|줄 시작과 테스트 출력 직후의 ABORT-WORKER를 모두 검출했다. 일반 로그 오인 여부, 조기 중단과 종료 코드 전파를 확인했다.|
|R9|충족|기존 8개 메서드의 빈 명단과 부분 삭제를 검출했다. 아래 자동 생성 조합은 별도 관리 대상이다.|
|R10|충족|두 국가와 세 도시의 독립 기대값으로 대상 혼입을 검출했다. 제품·VIEW 변형 12종은 덱스가 같은 검증 목적에 맞춰 독립 구성했다. 클로의 원본 스크립트는 제공되지 않았다.|
|R11|충족|Windows에서 가상환경 자식 프로세스가 작업 객체에 속하지 않는 현상을 확인했다. 기본 Python을 작업 객체에 먼저 등록한 뒤 가상환경을 실행해 강제 종료 후 잔존 프로세스 0개를 확인했다.|

### 회귀 통과와 Q3 재현

덱스의 두 전체 회귀 모두 G-04 빈 국가 조건에서 한 요청은 302로 한 행을 저장했고 다른 요청은 교착 1213으로 취소돼 500을 반환했다. 기존 도시가 있는 대조군은 두 요청 모두 302로 각각 한 행을 저장했다. 회귀는 알려진 결함의 오류 번호와 취소 결과까지 확인해 통과했다. **Q3는 두 실행 모두 재현됐으며 정상 목표인 두 등록 성공은 빈 국가 조건에서 미충족이다.**

[경합 테스트](../../../tests/coverage_races.py)의 `test_city_name_by_country`와 [잠금 관측](../../../tests/coverage_locks.py)의 `Pair.run`은 현재 국가 행 잠금, 도시명 중복 검사, INSERT 직전 동기화 및 두 연결의 RECORD 잠금 관측에 의존한다. Q3 수정 시 새 잠금 순서에 맞춰 관측 지점과 동기화를 함께 변경하고 1213·500 허용 분기를 제거한다. 양쪽 302, 국가별 새 행 하나, 기존 행 보존을 검증한다.

### 필수 명단의 잔여 위험

[RequiredResult.verify](../../../tests/run_regression.py)는 `test_all_types_and_review_mode`와 `test_review_only_links`에서 각각 국가·도시 × LIFE·WORK·TRIP·PICK의 8개 조합을 실행 중 검사한다. 총 16개는 `regression_ids.json`의 고정 시나리오 명단 밖에 있다. 메서드 이름이나 생성 규칙 변경으로 검사 범위가 줄어도 독립적인 명단 대조가 잡지 못할 수 있다. 후속 검토에서 조합별 고정 등록을 고려한다. 3단계 필수 61개와 회귀 287회에 이 16개를 추가 합산하지 않는다.

### 검증 주체와 증빙

클로는 Windows와 실제 Edge를 직접 검증하는 데 제약이 있었다. 아래는 덱스가 Windows에서 격리 MySQL 9.7.0과 실제 Edge로 실행한 기존 로그다. 각 환경에서 현행 253회, 마이그레이션 22회, 구형 재현 12회로 총 287회가 통과했다. 실패·오류·Skip·누락은 모두 0건이다.

|Python|전체 회귀와 독립 Edge 4종|실행기 자체 검사 5건|Windows 강제 종료|
|---|---|---|---|
|3.12.14|[전체](03-logs/qa-full312.log)|[자체 검사](03-logs/qa-self312.log)|[정리](03-logs/qa-qa_guard-312.log)|
|3.14.5|[전체](03-logs/qa-full314.log)|[자체 검사](03-logs/qa-self314.log)|[정리](03-logs/qa-qa_guard-314.log)|

[Q1·Q2·Q3 및 잔여 위험](../16-debt.md#stage3-close)은 계속 추적한다. 이번 종료 작업은 문서에 한정했다. main 병합과 4단계 착수는 별도 지시를 기다린다.
