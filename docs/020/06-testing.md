# 자동화 테스트 이해 및 실행 가이드

분석 기준 `main` · `6da83ffb3e7c7d6300b75479462a809c9a42e7a1` · [전체 목차](00-index.md)

[어떤 검사가 필요한가](#어떤-검사가-필요한가) · [격리 회귀 실행](#격리-회귀-실행) · [실패 읽기](#실패-읽기)

## 어떤 검사가 필요한가

단위 테스트는 날짜 계산처럼 작은 규칙을 고정한다. Flask 테스트 클라이언트는 브라우저 없이 요청을 보내며 가짜 DB 응답(모의 객체)을 쓸 수 있다. 통합 테스트는 실제 MySQL에서 키와 잠금까지 확인한다. 브라우저 테스트는 사용자가 누르는 버튼, 화면 크기, 저장 뒤 표시를 검사한다. 예를 들어 여행 링크가 사라지면 test_trip_urls.py의 차이 저장과 test_rating_browser.py의 실제 편집을 모두 비교한다.

## 격리 회귀 실행

Windows에서 Codex 내장 Python 3.12.14와 개인 개발 Python 3.14.5를 각각 별도 가상환경으로 검증했다. [1단계 보고서](reports/01-environment.md#격리-환경에서-재현)에 따라 requirements-test.txt, Node용 Playwright, Edge, MySQL 도구를 준비한다. 아래 명령은 해당 절차에서 지정한 가상환경과 Node 모듈 경로를 사용한다.

```powershell
$pythonExe = "$work\py\Scripts\python.exe"
& $pythonExe -B tests/run_regression.py --mode default
$defaultResult = $LASTEXITCODE
& $pythonExe -B tests/run_regression.py --mode 018-split
$splitResult = $LASTEXITCODE
Write-Output "default=$defaultResult split=$splitResult"
```

기본 MySQL 경로가 다르면 두 명령에 `--mysql-bin`과 설치된 bin 폴더 경로를 붙인다. 실행기 밖에서 개인 설정을 둔 채 통합 테스트 플래그를 켜지 않는다. default는 구 모드로 시작하고 018-split은 새 모드로 시작해 구 테스트에 맞춰 전환한다. 두 결과 모두 0이어야 한다. [상세 범위](15-tests.md)의 별도 브라우저 파일까지 자동 실행되는 것은 아니다.

## 실패 읽기

- Verified private MySQL 이전에 종료되면 바이너리 경로와 임시 디렉터리 권한부터 확인한다. 개인 서버로 대체하지 않는다.
- discovered 수, 실제 실행 수, FAIL(기대와 다름), ERROR(예외), skipped(조건 미충족)를 나눠 기록한다. Skip은 성공 근거가 아니다. 첫 실패의 파일·메서드와 마지막 예외를 읽는다.
- 같은 SHA와 환경에서 두 모드를 비교한다. 기준과 변경본의 상태 코드, JSON 키·정렬, 저장 후 행 수, 실패 후 원상 유지, 화면 캡처를 대조한다. test_parallel_saves처럼 경합하는 검사는 여러 번 반복해 어느 요청이 이겼는지보다 최종 목록의 일관성을 본다.
