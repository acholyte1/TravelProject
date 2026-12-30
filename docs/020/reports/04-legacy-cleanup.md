# 020 리팩토링 4단계 · 018 단일 실행 전환 최종 보고서

기준 `refactor/020-03-coverage` @ `4fab209fff6b7385df0a205c8375ed8019941eee`

작업 `refactor/020-04-legacy-cleanup` · [승인 설계](04-legacy-cleanup-plan.md) · [020 목차](../00-index.md)

## 최종 판정

**구현 및 자체 검증 승인 · 독립 QA 대상 고정 · 4단계 최종 승인 보류.** 현행 제품은 018로만 실행한다. 기존 287회에 구조 가드 검증 12회를 추가해 두 Python 환경에서 각각 299회가 통과했다. 독립 Edge 4종과 실행기 자체 검사 5건도 환경별로 통과했다. 독립 설계 리뷰는 종료됐으며 클로의 구현 독립 QA와 단계 최종 승인은 남아 있다.

전체 회귀 종료 뒤 누락했던 강제 시간 초과 진단을 별도로 실행했다. 최초 3.12에서 자식 프로세스의 종료 판정이 실패해 진단 코드를 보완했다. 이후 두 환경에서 해당 진단을 통과했다. **299회 결과는 진단 보완 전 실행 기록이다.** 보완 시 제품 코드와 회귀 실행기의 종료 로직은 바꾸지 않았다.

운영 전에는 기존 전환 검증을 거쳐야 한다. 자동 가드는 필수 구조와 상태 기록을 검사하며 이전 승인 이력이나 데이터 전환의 적정성까지 증명하지 않는다. Q1·Q2·Q3은 미해결이다.

[1. 변경 내용](#changes) · [2. 리뷰 후속 확인](#review) · [3. 검증 결과](#results) · [4. 재현 방법](#run) · [5. 파일·위험](#risks) · [6. 인계](#handoff)

<a id="changes"></a>

## 1. 실제 변경

- **4-2** [legacy_guard.py](../../../tests/legacy_guard.py)에서 고정 SHA `c41b8a09d2574fc1622bb286c2f3e5fe1cc7e499`의 옛 DB 모듈을 별도 Python 프로세스로 실행한다. 앱 분기 제거 전 [단독 스모크](04-logs/smoke.log)에서 미전환 대조 스키마는 연결, 상태 테이블만 있는 스키마와 trip_type만 있는 스키마는 각각 1644 거부를 확인했다. [기존 전환 22회](04-logs/baseline-migration.log)에서 legacyGuard와 reviewGate를 모두 확인했다.
- **4-3** app.py의 조회·목적 문맥과 13개 템플릿을 현행 경로로 고정했다. dashboard.py에는 두 공통 상수와 함수 8개가 남는다. dashboard_018의 집계, calendar_view의 누락 키 처리, group_trip_cities의 NULL·미제공 구분은 보존했다. CSS의 공용 체크박스 규칙은 유지하고 옛 선택자만 정리했다.
- **4-4** 국가·도시의 수동 상태·무제한 입력/저장 분기를 제거했다. 여행·방문·평점·삭제에서 기존 018 저장 조건, READ COMMITTED 설정과 목적지 잠금, 중복 검토, 기간·링크·순서 처리를 남겼다. 물리 횟수·무제한 값은 UPDATE 대상에 추가하지 않았다. visit_status 보완, 목적 VIEW와 마이그레이션 스크립트는 변경하지 않았다.
- **4-5** [db.py](../../../db.py)의 첫 업무 연결에서 data 기록과 필수 구조를 함께 검사한다. 일반 운영에 gate 호출이나 승인 키 입력을 추가하지 않았다. [실행기](../../../tests/run_regression.py)는 고정 버전에만 옛 실행 환경을 지정한다. 현행 앱에 옛 설정이나 함수가 재등장하면 실패시킨다.
- **4-6** [개별 ID 대응표](04-legacy-cleanup-plan.md#tests)의 기존 29개는 원래 ID를 유지한다. 공통 setUp 12개는 018 자료를 항상 준비한다. [신규 12개](../../../tests/test_018_access_guard.py)와 66개 하위 조건은 [고정 명단](../../../tests/coverage_contract.py) 및 [실행 명단](../../../tests/regression_ids.json)에서 대조한다. 기존 필수 61개는 별도 보존한다.

### 검증 과정에서 수정하거나 구분한 사항

1. Windows Git의 줄바꿈 변환으로 아카이브와 원본 blob의 바이트 대조가 실패했다. 해당 git archive 호출에만 core.autocrlf=false를 적용해 원본 대조를 유지했다. 저장소 설정은 변경하지 않았다.
2. 샌드박스 임시 경로에서 격리 MySQL이 1030과 InnoDB 오류 68을 반환했다. Windows 일반 임시 경로의 폐기용 서버에서 별도로 재검증했다. 개인 서버를 사용하지 않았다.
3. 첫 현행 실행에서 _dashboard_results.html의 구형 elif가 남아 템플릿 구문 오류로 3건이 실패했다. 해당 구형 문장만 제거하고 전체 템플릿 파싱을 확인했다. 최초 실패와 수정 후 전체 실행은 구분한다.
4. 첫 의도적 결함 주입에서 실패한 하위 사례 뒤 다음 단계가 손상된 준비 자료를 재사용했다. 주입 진단만 첫 실패 시 중단하도록 바꾸고, 일반 회귀는 전 항목 검증을 유지했다.

<a id="review"></a>
## 2. 설계 리뷰 후속 확인

|항목|관측과 한계|
|---|---|
|구형 모듈 격리|아카이브 주석·경로·필수 파일 원문을 대조한다. DB 프로브에는 필요한 파일만 추출한다. 자식에서 접속 대상을 제한하고 성공 신호·종료값을 함께 확인한다.|
|동일 구조의 다른 DB|두 실제 격리 스키마를 교차 조회하고 서버·계정·대상 식별값 차이는 모의 주입했다. 같은 서버의 같은 이름으로 복원된 DB 이력 구별은 보장하지 않는다. 오프라인 복원 전 워커 중지와 배포 전 검증, 복원 후 재기동이 필요하다.|
|운영 정책|미검토 발생 후에도 일반 조회·저장을 허용했다. 정상·미검토·기존 무제한 감사 차이 자료에서 새 Python 프로세스가 구조를 다시 검사한 뒤 통계 200을 반환했다. 검토 전용에서는 일반 요청이 503으로 차단됐다.|
|REVIEW_ONLY 부가 입력|유효한 검토 결정에 2024-02-29 또는 2024-02-30을 추가하면 모두 303이었다. 검토 경로는 부가 일반 날짜를 파싱하지 않는다. 공백을 포함한 특수일 및 URL 배열의 특수일은 422로 저장되지 않았다. 여행 자체의 날짜 검증과 구분한다.|
|화면·부분 응답|[기준 비교](04-logs/legacy_cleanup312.log)에서 활성 018 기준본의 일반 21개·검토 7개 응답을 현행의 옛 변수 미설정·0·1과 대조했다. 태그 사이 공백을 정규화한 HTML과 JSON, 상태·이동 위치, 부가 날짜 응답을 비교했다. 픽셀 단위 동일성은 검사 대상이 아니다.|
|G-04|국가 잠금과 INSERT 직전 실제 RECORD 잠금 관측, 성공 행·기존 행·실패 거래 검증을 보존했다. 빈 국가에 한해 1213과 500·미커밋을 함께 확인한다. 기존 도시 대조군 및 직렬 삽입은 각각 두 성공이 필수다.|

<a id="results"></a>
## 3. 검증 결과와 증빙

### 3.1 전체 회귀와 별도 검사

|환경|현행|전환|구형 재현|합계|독립 Edge|실행기 자체 검사|실패·오류·Skip·누락|
|---|---:|---:|---:|---:|---:|---:|---|
|[Python 3.12.14](04-logs/full312.log)|253|34|12|299|4/4|[5/5](04-logs/self312.log)|모두 0|
|[Python 3.14.5](04-logs/full314.log)|253|34|12|299|4/4|[5/5](04-logs/self314.log)|모두 0|

격리 MySQL 9.7.0과 실제 Edge에서 실행했다. 두 환경 모두 current·migration·history·edge 워커가 종료 코드 0으로 끝났고 최종 PASS가 기록됐다. Edge 대상은 도시 기간, 상세 닫기, 달력 필터, 여행 탐색 필터다.

|실행군|원본 ID|기존 추가·교차 실행|4단계 신규|환경별 실행|
|---|---:|---:|---:|---:|
|현행 018|234|19|0|253|
|마이그레이션|21|1|12|34|
|고정 SHA 구형 재현|5|7|0|12|
|합계|260|27|12|299|

현행 트리에서 수집한 287개는 현행 253개와 마이그레이션 34개다. 구형 트리에서 별도로 260개를 수집해 12개를 선택했다. 기준 커밋의 전체 회귀 287회와 현행 트리 수집 수가 우연히 같다.

기준 커밋의 regression_ids.json과 작업 트리를 대조해 기존 실행군·시나리오 보존을 확인했다. 두 전체 로그의 SCENARIOS를 고정 명단과 대조한 결과도 아래와 같다. 하위 조건은 메서드 실행 수에 더하지 않는다.

|하위 조건|메서드|환경별 확인 수|
|---|---:|---:|
|3단계 신규 및 기존 보강|16 + 4|55 + 6 = 61|
|그 이전의 보호 명단|8|18|
|4단계 구조 가드|12|66|
|고정 명단 합계|40|145|
|별도 자동 생성 URL 조합|2|16|

### 3.2 알려진 제품 결함

|ID|검증 결과|정상 목표|
|---|---|---|
|Q1|2024년 요약에 최초 방문 불확실 표시가 국가·도시 각 1건 남는 현행 결과를 보존했다.|선택 범위 기준 각 0건|
|Q2|국내 제외 및 국가 2 선택 시 제외된 여행까지 미등록 안내 1건으로 잡히는 현행 결과를 보존했다.|안내 0건|
|Q3|두 환경 모두 빈 국가 동시 등록에서 교착 1213, HTTP 302·500 각 1건, 피해 거래 취소 1건을 기록했다. 기존 도시 대조군은 302 두 건이다.|유효한 두 등록 모두 성공하고 국가별 한 행씩 저장|

세 항목의 회귀 통과는 알려진 동작과 정상 대조군을 구분해 확인했다는 의미다. 결함 해결 판정은 별도 수정과 검증을 거쳐야 한다.

### 3.3 결함 주입과 강제 종료

[3단계 변형 재검사](04-logs/mutations312.log)는 Python 3.12에서 폐기용 서버 하나와 변형별 새 인터프리터·임시 스키마를 사용했다. 제품·VIEW 독립 변형 12종과 대상 혼입 2종, 기존 검증 보강 변형 3종, 단언·동기화 변형 24종을 모두 검출하고 명단 오류 6종을 거부했다. [Windows 3.12](04-logs/qa_guard312.log)와 [Windows 3.14](04-logs/qa_guard314.log)에서 중단 신호와 하위 프로세스 정리를 대조했다. 별도 force까지 기존 25종을 모두 검증했다.

**강제 시간 초과 보완** 최초 3.12 실행은 active=0과 포트·임시 경로 정리 후에도 OpenProcess 성공만으로 child remained를 보고했다. 당시 종료 신호를 측정하지 않아 실제 생존 여부는 소급 확정할 수 없다. 진단에서 현재 프로세스가 살아 있음을 대조하고, 자식 PID 소멸 또는 WaitForSingleObject의 즉시 종료 신호를 확인하도록 수정했다. 권한 오류·미종료는 실패한다. 18초 제한과 제품·실행기 종료 로직은 유지했다. [3.12.14](04-logs/force312.log) 19.52초, [3.14.5](04-logs/force314.log) 19.58초로 둘 다 시간 초과를 그룹 실패로 전파했고 활성 0개, 자식 종료, 포트 폐쇄, 임시 경로 정리, 진단 종료 코드 0을 확인했다. 보완 후에는 해당 진단만 재실행했다.

로그의 사용자 홈 경로는 비식별 처리했다. [샌드박스 초기 오류](04-logs/pre-migration.log)와 [템플릿 수정 전 실행](04-logs/current-first.log)은 원인 추적 자료로만 보존한다.

[마이그레이션 단독 실행](04-logs/migration-first.log)에서 34개 및 신규 필수 하위 조건 66개가 통과했다. 기존 등록 28개 메서드와 신규 12개 메서드를 구분해 보호한다. [신규 결함 주입](04-logs/legacy_faults312.log)은 임시 모듈에서 상태 행 단독 통과, 캐시 혼용, 운영 gate 호출, 날짜 차단 제거, 검토 예외 확대를 검출했다. 프로세스 설정 혼입·포트 오류, 신호 누락·중복, 허용 결과 뒤바뀜도 구분했다.

의도적 실패의 오류 출력은 그 결함을 검출한 근거다. 전체 회귀 판정에는 정상 소스 실행 결과만 사용한다.

<a id="run"></a>
## 4. 재현 방법

[격리 환경](01-environment.md)에서 두 Python 실행 경로와 NODE_PATH를 준비하고, 각 가상환경의 python.exe로 아래 명령을 실행한다. 일반 앱으로 개인 DB에 연결할 필요가 없다. 테스트 실행기가 별도 루프백 포트와 임시 스키마를 만든다. 작업 중인 실제 DB로 테스트 환경 변수를 설정하지 않는다.

```powershell
& $pythonExe -V
& $pythonExe -B tests/legacy_guard.py
& $pythonExe -B tests/check_regression_runner.py
& $pythonExe -B tests/run_regression.py --mode migration
& $pythonExe -B tests/run_regression.py --mode 018-full
& $pythonExe -B tests/check_legacy_cleanup.py
& $pythonExe -B tests/check_legacy_faults.py
& $pythonExe -B tests/check_phase4_mutations.py
& $pythonExe -B tests/check_coverage_faults.py force
```

<a id="risks"></a>
## 5. 변경 파일과 잔여 위험

|범위|경로|
|---|---|
|제품|app.py, db.py, dashboard.py, static/css/archive.css, static/js/travel.js|
|템플릿|templates/countries/{_cities,_detail,_form,list}.html, templates/locations/{_detail,_form,list}.html, templates/trips/{_form,_info,detail,locations}.html, templates/dashboard.html, templates/_dashboard_results.html|
|테스트|tests/test_018_expand_mysql.py, test_018_independent_review.py, test_dashboard_018_http.py, test_trip_countries.py, test_trip_urls.py, test_018_access_guard.py|
|실행기·검증|tests/run_regression.py, legacy_guard.py, coverage_contract.py, regression_ids.json, check_regression_runner.py, check_coverage_faults.py, check_qa_coverage.py, check_qa_mutations.py, check_legacy_cleanup.py, check_legacy_faults.py, check_phase4_mutations.py|
|문서|README.md, docs/020/{00-index,06-testing,07-operations}.md, docs/020/reports/{04-legacy-cleanup-plan,04-legacy-cleanup}.md 및 04-logs/|

- [Q1·Q2·Q3](../16-debt.md#stage3-close)는 미해결이다. Q1·Q2는 현재 결함 재현 단언과 정상 대조군을 유지했다. Q3 수정 시 현재 잠금 관측 지점과 1213 허용 분기를 같이 검토한다.
- 가드는 같은 열을 반환하는 잘못된 VIEW 계산과 운영 중 동일 식별자의 무통지 복원을 완전 구별할 수 없다. 사전 검증·워커 재시작 및 집계 테스트가 계속 필요하다. 검증 연결의 시간 제한 복원은 고정 PyMySQL의 내부 속성에 의존하므로 버전 변경 시 재검증한다.
- 고정 커밋 객체가 없는 얕은 복제본은 history와 migration을 실행할 수 없다. 임의 대체나 Skip 없이 실패한다. URL 자동 생성 16개 조합은 여전히 실행 시 검사하고 독립 고정 명단에는 없다.
- DB 물리 구조·마이그레이션 원본·개인 DB를 변경하지 않았다. 스키마 조작과 결함 주입은 폐기용 서버 및 임시 복사본에서 수행했다. 제품 결함 수정, MVC 개편, 병합·배포는 포함하지 않았다.

<a id="handoff"></a>
## 6. 독립 QA 인계 상태

- 인계 기준은 이 보고서를 포함하는 작업 브랜치의 QA 고정 커밋이다. 부모 커밋은 4fab209fff6b7385df0a205c8375ed8019941eee다. 이 커밋은 검토 대상 고정용이며 단계 최종 승인은 보류한다.
- 독립 QA에서는 동일 식별자 DB 복원 시 재기동 절차, 구형 프로세스와 현행 설정의 격리, 검토 전용의 허용 경로, G-04 잠금 관측, Windows 종료 신호 판정을 우선 확인한다.
- 이번 최종 정리에서는 기존 로그와 명단을 다시 대조했다. 추가 제품 변경이나 전체 회귀 재실행은 하지 않았다. 5단계 MVC 작업은 시작하지 않았다.

### 6.1 전체 회귀 이후 변경과 재실행 판단

작업 기록과 Windows 파일 시각을 대조했다. 12월 30일 전체 로그 생성 시각은 3.12가 20:04:39, 3.14가 20:09:53이다. 제품 파일의 가장 늦은 수정은 app.py·db.py 20:03:37, tests/run_regression.py는 19:56:52였다. tests/worker_guard.py는 기준 SHA와 동일하다. 전체 회귀 시작 이후 제품 코드·회귀 대상 테스트·실행 명단·실행기 종료 로직의 변경 흔적은 없다. 당시 원본 파일별 해시는 남지 않아 시점 간 바이트 동일성까지 증명할 수는 없다.

|시점|파일과 검증 근거|재실행 판단|
|---|---|---|
|전체 회귀 진행 중|tests/check_legacy_cleanup.py, check_legacy_faults.py, check_phase4_mutations.py, check_regression_runner.py와 README.md, docs/020/06-testing.md, 07-operations.md|별도 진단과 안내 변경이다. 각 진단 결과는 §2·3에 연결했다. 전체 실행기가 이 진단을 불러오지 않는다.|
|전체 회귀 종료 후|tests/check_coverage_faults.py의 terminated와 force 분기|OpenProcess 성공 여부만으로 실패하던 판정을 PID 소멸 또는 종료 신호 확인으로 변경했다. 현재 프로세스 생존도 대조한다. force 외 기존 주입 경로 및 회귀 실행기는 그대로여서 두 환경의 force 재실행으로 검증했다. 최초 실패 로그는 재실행 때 덮어썼으며 §3의 경과와 최종 로그를 구분한다.|
|결과 정리·인계|docs/020/00-index.md, 이 결과 보고서, 04-logs/의 실행 증빙과 force312.log·force314.log|사용자 경로 비식별화와 줄 끝 공백 정리, 종료 진단 증빙 추가 및 승인 상태 갱신이다. 전체 ID와 시나리오를 로그에 다시 대조했다. 실행 결과에 영향을 주지 않는다.|

### 6.2 설계 대비 구현과 확인 범위

R1의 구조 검사와 R3의 날짜 정책은 승인 범위대로 적용했다. R2에서는 별도 프로세스의 DB 검증에 필요한 원본 파일 4개만 추출하고 history는 전체 아카이브를 쓴다. 두 방식 모두 같은 고정 SHA를 사용한다. R4의 재유입 검사는 제품 문자열 검색과 dashboard.py의 함수 구문 트리 검사, 환경 조합별 응답 비교를 결합했다. 동적 호출 전체에 대한 정적 증명이나 화면 픽셀 비교는 제공하지 않는다. R5의 기존 실행 명단은 그대로이며 신규 12개만 migration_extra에 추가했다.

|[신규 변형](../../../tests/check_legacy_faults.py)|[실제 검출 결과](04-logs/legacy_faults312.log)|
|---|---|
|marker_only · data 기록만 있으면 통과|partial_prepare에서 필수 예외 누락 검출|
|cache_mix · 서버·스키마·계정 구분 제거|cache_scope에서 다른 DB 접근 거부 누락 검출|
|runtime_gate · 앱에서 전체 gate 호출|post_cutover_unreviewed에서 정상 200 대신 500 검출|
|sentinel · 특수일 필터 무력화|review_only에서 422 대신 303 검출|
|review_write · 일반 여행 등록 경로 허용|review_only에서 503 대신 422 검출|
|config · config 선로드 / port · 기본 포트 강제|각각 ENV_ERROR|
|missing_signal · 성공 신호 누락 / duplicate_signal · 신호 중복|각각 RUNNER_ERROR|
|false_success · 거부해야 할 연결의 기대값 반전|REGRESSION_FAILURE|
