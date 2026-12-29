# 020 1단계 실행 환경 및 버전 관리 결과 보고서

2026-12-29 · 기준 `main` / `6da83ffb3e7c7d6300b75479462a809c9a42e7a1` · 작업 브랜치 `refactor/020-01-environment`

[버전 기준](#버전-기준) · [패키지 구분](#패키지-구분) · [의존성 검증](#의존성-검증) · [격리 환경에서 재현](#격리-환경에서-재현) · [브라우저 화면 크기](#브라우저-화면-크기) · [회귀 비교](#회귀-비교)

**판정** 3.12.14와 3.14.5 모두 고정 의존성 설치와 앱 실행에 성공했다. 필수 패키지 버전 고정 누락은 0개다. 회귀는 두 환경 모두 동일한 버튼명 검사 1건이 실패해 전체 통과 상태는 아니다.

## 버전 기준

[019 최종 기록](../../019-trip-urls.md)과 이번 Windows x64 측정값을 구분했다. 019에 기록되지 않은 버전은 당시 사용값으로 소급하지 않는다.

| 대상 | 기존 근거 | 1단계 기준과 확인 방법 |
|---|---|---|
| 개인 개발 Python | 기존 venv/pyvenv.cfg의 3.14.5 | 로컬 실행 파일 3.14.5로 새 가상환경을 만들고 pip 26.1.1로 설치했다. 기존 개발 venv는 변경하지 않았다. |
| Codex 회귀 Python | 019 당시 3.12.13 | 지정 경로에서 현재 3.12.14 확인. 이 실행 파일에서 새 venv 생성, pip 25.0.1 사용 |
| 운영용 MySQL | Windows MySQL97 서비스에 등록된 서버 실행 파일 | 파일 버전 9.7.0.0 (MySQL 9.7.0). 개인 DB에 접속해 서버 응답을 확인하지 않았다. |
| 테스트 MySQL | 019에서 9.7.0 | 임시 인스턴스의 SELECT VERSION() 결과 9.7.0, REPEATABLE-READ |
| Node.js | 현재 Codex 런타임 | 24.24.0, Node 테스트 실행용 |
| npm / pnpm | 기존 저장소에 JS 패키지 명세·잠금 파일 없음 | Windows 및 Codex 명령 경로에서 npm 미확인. 설치된 pnpm 11.25.0을 사용했다. npm 설치나 교체는 하지 않았다. |
| Python Playwright | 기존 로컬 브라우저 검증 패키지 | 1.66.1. 패키지에 포함된 드라이버의 Node는 26.15.1이며 별도 설치 대상이 아니다. |
| Node Playwright | 현재 Codex의 playwright와 playwright-core | 각각 1.62.1. 두 언어의 Playwright 버전은 독립적으로 유지한다. |
| Microsoft Edge | 019에서 159.0.4402.78 | 실행 중 확인한 159.0.4402.78 |
| Chromium | 019 별도 버전 미기록 | Edge가 보고한 내장 엔진 159.0.8154.113. 독립 Chromium 바이너리는 이번 실행에서 사용하지 않았다. |
| ECharts | 저장소 static/vendor/echarts-5.6.0 | 라이브러리의 version 값 5.6.0. 브라우저와 지도 SVG 검사에서 같은 파일 사용 |
| 지도 자료 | scripts/build_world_map.py 및 [지도 문서](../../018-map.md) | Natural Earth 5.1.2의 50m 자료 기반. 저장소의 정적 파일을 그대로 사용 |

Playwright가 자체적으로 내려받을 수 있는 Chromium 버전과 실제 Edge의 엔진 버전은 다르다. Python 패키지의 browsers.json에는 161.0.8219.4, Node 패키지에는 151.0.7922.34가 명시돼 있다. 이번에는 두 브라우저를 설치하지 않았다. Edge 버전은 Playwright의 browser.version과 로컬 테스트 페이지의 userAgentData.fullVersionList로 대조했다. Edge나 Codex 런타임이 자동 갱신되면 회귀 시작 전에 실제 값을 다시 기록한다.

## 패키지 구분

| 범위 | 고정 버전과 용도 |
|---|---|
| [제품 직접 의존성](../../../requirements.txt) | Flask 3.1.3 웹 요청, PyMySQL 1.2.4 DB 연결, python-dotenv 1.2.4 설정 로딩 |
| 제품 간접 의존성 | blinker 1.9.0, click 8.5.1, itsdangerous 2.2.0, Jinja2 3.1.6, MarkupSafe 3.0.4, Werkzeug 3.1.9. Flask와 템플릿 실행에 필요하고 테스트도 Werkzeug를 직접 사용한다. |
| [테스트 추가 패키지](../../../requirements-test.txt) | 제품 목록을 포함하고 Playwright 1.66.1과 해당 버전이 요구하는 greenlet 3.5.6을 추가한다. unittest는 표준 라이브러리다. |
| [Node 테스트](../../../package.json) | CJS 브라우저 검사에만 playwright가 필요하다. [pnpm 잠금 파일](../../../pnpm-lock.yaml)은 playwright-core 등 하위 의존성과 무결성 값을 포함한다. fsevents는 macOS 선택 의존성이다. |

루트·scripts·tests Python 파일의 import와 설치 메타데이터, CJS의 require를 대조했다. 기존 개발 venv와 임시 검증 패키지에서 확인한 버전만 사용했다. 제품 실행에는 Node 패키지 설치가 필요 없다. ECharts는 저장소에 포함되며 배포 파일 SHA-256은 `873A889DA5ECF780D88CE440CEBCC75B57EF405B2CF08F78F43554F864B1B2BD`이다.

## 의존성 검증

각 Python 가상환경에서 설치된 배포 패키지의 Requires-Dist(필수 하위 패키지 선언)를 재귀적으로 확인했다. Windows와 각 Python 버전에서 적용되는 조건을 평가하고 요청하지 않은 선택 기능은 제외했다. 제품은 Flask, PyMySQL, python-dotenv에서 시작했고 테스트는 Playwright와 직접 사용하는 Werkzeug도 포함했다. 계산한 집합을 두 requirements 파일의 정확한 버전 지정(==) 및 실제 설치 목록과 대조했다. 설치 도구인 pip는 별도 기록했다.

| Python | 제품 필수 / 고정 | 테스트 포함 필수 / 고정 | 누락 | 불필요한 고정 | 버전 불일치 | pip check |
|---|---:|---:|---:|---:|---:|---|
| 3.12.14 | 9 / 9 | 11 / 11 | 0 | 0 | 0 | 통과 |
| 3.14.5 | 9 / 9 | 11 / 11 | 0 | 0 | 0 | 통과 |

두 환경에서 Python Playwright 1.66.1의 필수 선언은 `greenlet>=3.1.1,<4.0.0` 하나였다. 고정한 3.5.6이 충족한다. greenlet에는 문서 생성 및 자체 테스트용 선택 패키지만 있다. 이 버전 조합에서 pyee와 typing-extensions는 필수 의존성에 포함되지 않는다. 누락이 없어 보완 단계에서 고정 목록을 바꾸지 않았다.

설치 상태를 다시 확인할 때는 아래의 설치 과정 후 각 환경에서 `& $python -m pip inspect --local`로 배포 메타데이터를 읽고, `& $python -m pip list --format=freeze`로 실제 버전을 비교한다. pip check만으로는 설치된 패키지가 명세에서 빠졌는지 확인할 수 없다.

## 격리 환경에서 재현

새 Windows PowerShell에서 저장소 루트를 열고 위 버전의 Python, Node, pnpm, Edge, MySQL 서버·클라이언트 실행 파일을 준비한다. 기존 개발 venv와 개인 DB를 사용하지 않는다. 아래는 온라인 설치 예시다. 3.12.14 검증의 Python 설치에는 로컬 pip 캐시에서 같은 버전의 Windows용 wheel(설치 패키지)을 별도 디렉터리로 복사하고 두 install 명령에 `--no-index --find-links <wheel 디렉터리>`를 추가했다. 3.14.5에서는 두 install 명령에 --only-binary=:all: 및 --find-links로 기존 wheel 경로를 추가하고 pip 캐시와 패키지 저장소를 함께 사용했다. MarkupSafe와 greenlet은 CPython 3.14 전용 Windows x64 wheel을 사용했다. greenlet 3.5.6은 새로 다운로드했다. 3.12 전용 바이너리를 복사하지 않았다. 두 환경에서 같은 잠금 파일로 준비된 Node 테스트 패키지를 사용했다.

```powershell
$base = Join-Path $HOME '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
# 개인 개발 버전을 검증할 때만 다음 줄의 주석을 해제한다.
# $base = Join-Path $env:LOCALAPPDATA 'Python\pythoncore-3.14-64\python.exe'
& $base -V
if ($LASTEXITCODE) { throw 'Python 실행 경로 확인 필요' }
node -v
pnpm.cmd --version
$work = Join-Path $env:TEMP ("travel-020-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
$env:PYTHONPATH = $null
$env:PYTHON_DOTENV_DISABLED = '1'
$env:PYTHONUTF8 = '1'
& $base -m venv "$work\py"
if ($LASTEXITCODE) { throw '가상환경 생성 실패' }
$python = "$work\py\Scripts\python.exe"
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE) { throw '제품 패키지 설치 실패' }
& $python -m pip check
if ($LASTEXITCODE) { throw '제품 의존성 오류' }
& $python -B -c "import os; os.environ.update(dict.fromkeys(('DB_HOST','DB_USER','DB_PASSWORD','DB_NAME'),'unused')); from app import app; assert app.test_client().get('/').status_code == 200"
if ($LASTEXITCODE) { throw '홈 응답 검사 실패' }
& $python -m pip install -r requirements-test.txt
if ($LASTEXITCODE) { throw '테스트 패키지 설치 실패' }
& $python -m pip check
if ($LASTEXITCODE) { throw '테스트 의존성 오류' }

Copy-Item package.json,pnpm-lock.yaml -Destination $work
pnpm.cmd --dir $work install --frozen-lockfile --ignore-scripts
if ($LASTEXITCODE) { throw 'Node 잠금 설치 실패' }
$env:NODE_PATH = "$work\node_modules"
node -p "require.resolve('playwright')"
$env:TRAVEL_TEST_CHROMIUM_BIN = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
$env:CHROMIUM_EXECUTABLE = $null
$env:TRIP_URL_SCREENSHOTS = $null
$env:DASHBOARD_SCREENSHOT_DIR = $null
$results = @{}
foreach ($mode in 'default','018-split') {
    & $python -B tests/run_regression.py --mode $mode
    $results[$mode] = $LASTEXITCODE
}
$results
if ($results.Values -ne 0) { throw '실패한 회귀 모드가 있습니다.' }
```

기존 node_modules가 있으면 NODE_PATH보다 먼저 선택될 수 있다. 깨끗한 작업 사본에서 require.resolve가 위 임시 디렉터리를 가리키는지 확인한다. pnpm.cmd가 경로에 없다면 같은 설치본의 pnpm/bin/pnpm.cjs를 node로 실행할 수 있다. 이번 설치도 이 방법을 사용했다.

[실행기](../../../tests/run_regression.py)는 임시 서버의 데이터 폴더, 포트, 격리 수준을 대조하고 외부 연결을 제한한다. MySQL 경로가 다르면 실행기 호출에 `--mysql-bin`과 bin 폴더를 추가한다. 013 검사에는 별도 명명된 파이프를 사용한다. 종료 후 실행기가 자체 서버와 데이터를 정리한다. 위 $work에는 재현용 패키지가 남는다. default는 기존 모드로 시작하고 018-split은 11개 모듈의 기존 예외와 개별 테스트 전환을 유지한다. 전역 018 강제 실행은 1단계 검증 범위에서 제외했다.

## 브라우저 화면 크기

단위는 브라우저 콘텐츠 영역의 CSS 픽셀이다. 좁은 화면도 데스크톱 Edge에서 실행했다. 별도 지정 없는 newPage의 기본값은 1280×720이다.

| tests/ 아래 검사 | 너비 × 높이 |
|---|---|
| test_dashboard_browser.py | 1440×1000, 390×844 |
| admin-buttons-edge.cjs | 1280×900 |
| rating-edge.cjs | 1100×560 |
| travel-sort-edge.cjs | 1280·1024·375 × 800 |
| city-order-edge.cjs | 390×844 |
| visit-details-edge.cjs | 390×700, 1280×800 |
| trip-urls-edge.cjs | 기본값과 1440·390·320 × 900 |
| 별도 city-period-edge.cjs | 기본값 |
| 별도 detail-close-edge.cjs | 1440·390·320 × 850 |
| 별도 calendar-filters-edge.cjs, travel-filters-edge.cjs | 1280·375·320 × 850 |

world-map-ssr.cjs는 Node에서 SVG를 생성하며 브라우저 화면 크기와 무관하다.

## 회귀 비교

### 019 기록과 020 내장 Python 3.12.14 비교

제품 9개만 설치한 상태에서 개인 .env 로드를 차단하고 임시 설정으로 Flask 테스트 클라이언트의 GET / 응답 200을 확인했다. 테스트 패키지 2개 추가 전후 pip check 모두 통과했다. Node 잠금 설치에서 Windows 패키지 2개가 설치됐고 Edge 실행과 모듈 경로를 확인했다.

| 실행 | 019 최종 통과 / 실행 | 3.12.14 통과 / 실행 | 실패 | 오류 | Skip | 3.12.14 소요 | 종료 코드 |
|---|---:|---:|---:|---:|---:|---:|---:|
| default | 260 / 260 (168.006초) | 259 / 260 | 1 | 0 | 0 | 110.893초 | 1 |
| 018-split | 260 / 260 (139.573초) | 259 / 260 | 1 | 0 | 0 | 120.811초 | 1 |
| 별도 Edge 4종 | 4 / 4 | 4 / 4 | 0 | 0 | 0 | 개별 시간 미측정 | 각 0 |

두 모드가 같은 260개 메서드를 실행한다. 019 당시 두 모드 모두 실패·오류·Skip은 0건이었다. 이번에도 두 모드의 발견 수와 실행 수는 같았다. 시간은 단일 실행 관측값이므로 성능 개선의 근거로 쓰지 않는다.

**공통 실패 1건**은 [test_trips.py 234행](../../../tests/test_trips.py#L234)의 `TripModalTest.test_detail_links_to_edit_and_existing_itinerary_page`다. 테스트는 ‘방문 국가 관리’를 기대하고 [현재 템플릿 15행](../../../templates/trips/_detail.html#L15)은 같은 주소에 ‘여행 상세’를 표시한다. 019 마지막 커밋 `6479ff4`와 현재 main의 추적 파일 차이는 이 문구 한 줄이다. 같은 가상환경에서 Jinja에 Git의 두 템플릿을 메모리로 각각 제공해 해당 검사만 재실행했다. 이전 템플릿은 통과했고 현재 템플릿은 실패했다. 1단계에서는 UI와 테스트를 유지했다. 테스트의 버튼명 기대값 수정은 2단계로 이관한다.

### 개인 개발 Python 3.14.5 보완 검증

기존 개발 venv와 3.12 환경을 분리하고 시스템 패키지 상속을 끈 새 가상환경을 사용했다. 제품 패키지만 설치한 후 GET / 응답은 200이었다. 테스트 패키지 추가 전후 pip check는 모두 통과했다. 각 실행에서 별도 MySQL 9.7.0 서버의 REPEATABLE-READ 설정을 확인했다.

| 실행 | 통과 / 실행 | 실패 | 오류 | Skip | 소요 | 종료 코드 |
|---|---:|---:|---:|---:|---:|---:|
| default | 259 / 260 | 1 | 0 | 0 | 126.915초 | 1 |
| 018-split | 259 / 260 | 1 | 0 | 0 | 134.503초 | 1 |
| 별도 Edge 4종 | 4 / 4 | 0 | 0 | 0 | 개별 시간 미측정 | 각 0 |

두 Python 버전의 두 모드에서 나온 로그 4개를 비교했다. 실행한 260개 테스트 이름과 실패한 버튼명 검사 1건이 모두 일치했다. 이 범위에서 3.14.5로 인한 추가 실패는 없었다. 별도 Edge 4종도 3.14.5로 실행한 격리 서버와 기존 Node 환경에서 다시 확인했다.

### 별도 Edge 재현 조건

별도 4종은 019처럼 실행기 전체 건수에서 분리했다. [private_mysql](../../../tests/run_regression.py) 안에서 017 기본 모드로 [VisitMySQLTest.setUp](../../../tests/test_visit_mysql.py)을 실행해 기존 테스트 스키마를 준비했다. 합성 대륙 1개, 국가와 도시 각각 4개, 여행 2개를 사용했다. 각 국가에 도시 하나씩을 연결하고 두 여행에 두 쌍씩 배정했다. 여행·방문 기간은 모두 2025-01-01부터 01-05까지로 맞췄다. 해당 테스트의 연결 대체가 유효한 동안 Werkzeug 서버를 루프백 임의 포트에서 실행했다. Node로 city-period는 자체 폼, detail-close는 서버 루트, calendar-filters는 /calendar, travel-filters는 /travel 주소를 사용했다. 서버 종료와 테스트 정리 후 임시 DB를 폐기했다. 이 준비 과정은 일회성 검증으로 수행했으며 기존 실행기에 추가하지 않았다.

## 변경 및 인계

- 1단계에서 requirements.txt에 제품 의존성을 고정하고 requirements-test.txt를 분리했다. package.json과 pnpm-lock.yaml로 Node 테스트 의존성을 관리하며 .gitignore에서 node_modules를 제외한다.
- [AGENTS.md](../../../AGENTS.md)와 [README](../../../README.md), [테스트 안내](../06-testing.md), [운영 안내](../07-operations.md)에 현재 Python 실행 기준을 반영했다. 018·019 당시의 3.12.13 기록은 유지했다.
- [020 목차](../00-index.md)에서 이 보고서로 연결한다. 후속 단계도 `docs/020/reports/`에 번호별로 기록한다.
- 기존 제품 기능·UI·테스트 코드와 개인 DB는 변경하지 않았다. 작업 브랜치에 미커밋 상태로 보관하며 Stage·Commit·Push·병합은 진행하지 않았다.
