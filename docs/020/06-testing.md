# 자동화 테스트 이해 및 실행 가이드

분석 기준 `main` · `6da83ffb3e7c7d6300b75479462a809c9a42e7a1` · [전체 목차](00-index.md)

[어떤 검사가 필요한가](#어떤-검사가-필요한가) · [격리 회귀 실행](#격리-회귀-실행) · [실패 읽기](#실패-읽기)

## 어떤 검사가 필요한가

단위 테스트는 날짜 계산처럼 작은 규칙을 고정한다. Flask 테스트 클라이언트는 브라우저 없이 요청을 보내며 가짜 DB 응답(모의 객체)을 쓸 수 있다. 통합 테스트는 실제 MySQL에서 키와 잠금까지 확인한다. 브라우저 테스트는 사용자가 누르는 버튼, 화면 크기, 저장 뒤 표시를 검사한다. 예를 들어 여행 링크가 사라지면 test_trip_urls.py의 차이 저장과 test_rating_browser.py의 실제 편집을 모두 비교한다.

## 격리 회귀 실행

020 4단계 QA 보완 기준으로 현행 253회·전환 39회·고정 재현 12회와 독립 Edge 4종을 검사한다. migration과 history 모두 로컬 Git에 c41b8a09d2574fc1622bb286c2f3e5fe1cc7e499 객체가 필요하다. tests/legacy_guard.py는 임시 MySQL에서 과거 연결 거부를 단독 확인한다. tests/check_legacy_cleanup.py는 기준 4fab209f와 현재의 화면 및 응답을 비교한다. 각각 아래와 동일한 Python으로 실행한다.

**환경 의존성** — tests/test_018_access_guard.py의 test_schema_case 중 windows 조건은 Windows 격리 MySQL 9.7.0의 `@@lower_case_table_names=1`을 직접 확인한다. 소문자로 생성한 ASCII 스키마에 대문자 설정으로 접근하는 시험이다. 0·2는 응답을 모의한 분기 검증만 수행한다. 다른 모드에서 windows 조건이 실패하면 우선 서버 초기화 환경을 확인한다. 필수 검사를 건너뛰거나 개인 DB 설정을 바꾸지 않는다. [DB 이름 제한](07-operations.md#시작-전)도 참고한다.

독립 진단 `python -B tests/check_calendar_qa.py`는 동일한 Windows 테스트 환경과 NODE_PATH에서 실행한다. 테스트 서버의 유휴 연결, 오류 주입 3종과 실제 Edge 달력 5회 반복을 확인한다. 전체 회귀 304회 및 독립 Edge 4종과 별도로 집계한다.

Windows에서 Codex 내장 Python 3.12.14와 개인 개발 Python 3.14.5를 각각 별도 가상환경으로 검증했다. [1단계 보고서](reports/01-environment.md#격리-환경에서-재현)에 따라 requirements-test.txt, Node용 Playwright, Edge, MySQL 도구를 준비한다. 아래 명령은 해당 절차에서 지정한 가상환경과 Node 모듈 경로를 사용한다.

```powershell
$pythonExe = "$work\py\Scripts\python.exe"
& $pythonExe -V
& $pythonExe -B -u -X utf8 tests/run_regression.py --mode 018-full
if ($LASTEXITCODE -ne 0) { throw "전체 회귀 실패" }
& $pythonExe -B -X utf8 tests/check_regression_runner.py
if ($LASTEXITCODE -ne 0) { throw "실행기 자체 검사 실패" }
```

020 2단계부터 전체 실행에는 기준 커밋 `c41b8a09d2574fc1622bb286c2f3e5fe1cc7e499`을 읽을 수 있는 Git 저장소가 필요하다. 기본 MySQL 경로가 다르면 run_regression.py에 `--mysql-bin`과 설치된 bin 폴더 경로를 붙인다. 실행기 밖에서 개인 설정을 둔 채 통합 테스트 플래그를 켜지 않는다. [2단계 보고서](reports/02-test-transition.md#logs)에 독립 브라우저 4종과 과거 재현을 포함한 전체 판정 기준이 있다.

## 실패 읽기

- Verified private MySQL 이전에 종료되면 바이너리 경로와 임시 디렉터리 권한부터 확인한다. 개인 서버로 대체하지 않는다.
- COLLECT의 수집·선택 수, 실제 실행 수, FAIL(기대와 다름), ERROR(예외), skipped(조건 미충족)를 나눠 기록한다. Skip은 성공 근거가 아니다. 첫 실패의 파일·메서드와 마지막 예외를 읽는다.
- 같은 실행 환경에서 [원본별 대응표](reports/02-test-transition.md#mapping)로 비교 대상을 찾는다. 기준과 변경본의 상태 코드, JSON 키·정렬, 저장 후 행 수, 실패 후 원상 유지, 화면 캡처를 대조한다. test_parallel_saves처럼 경합하는 검사는 여러 번 반복해 어느 요청이 이겼는지보다 최종 목록의 일관성을 본다.
