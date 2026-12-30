# 여행 기록 관리 프로젝트 (TravelProject)

개인 여행 기록을 한곳에서 관리하고, 어느 국가와 도시를 언제 방문했는지 쉽게 찾아보기 위한 웹 애플리케이션이다. 방문한 곳뿐 아니라 거주한 곳과 앞으로 방문하고 싶은 곳도 관리한다.

## 주요 기능

| 기능 | 설명 |
| --- | --- |
| 국가 관리 | 국가 등록·조회·수정, 방문 상태 및 방문 횟수 관리 |
| 도시 관리 | 국가별 도시 및 여행지 등록·조회·수정 |
| 여행 관리 | 여행 이름, 기간, 메모 및 방문 국가·도시 관리, 여행 기록 삭제 |
| 여행 기록 검색 | 국가·도시 통합 검색 및 필터링 |
| 만년 달력 | 연도에 관계없이 월·일별 과거 여행 기록 조회 |

국가와 도시의 한글 이름을 관리할 수 있으며, 방문 횟수를 셀 필요가 없는 경우 무제한 방문 여부를 별도로 설정할 수 있다.

## 개발 및 실행 환경

Windows에서 검증한 Python은 개인 개발용 3.14.5와 Codex 내장 3.12.14다. [020 1단계 실행 환경 보고서](docs/020/reports/01-environment.md)에 설치 순서와 두 모드의 회귀 결과를 기록했다.

- Python 3.11 이상 (MySQL 통합 테스트의 최소 요구 버전)
- Flask: 웹 서버 및 화면 처리
- MySQL: 여행 데이터 저장 (CHECK 강제 적용에 필요한 최소 버전 8.0.16, 전체 검증 버전은 9.7.0 및 8.0.46). MariaDB는 지원 대상이 아니다.
- PyMySQL: 데이터베이스 연결
- python-dotenv: 환경변수 관리
- HTML, CSS, JavaScript: 화면 구성 및 사용자 입력 처리

현재 개인 PC에서 로컬로 실행하는 용도로 개발하고 있다.

## 설치 및 실행

아래 명령은 Windows PowerShell 기준이며, 프로젝트 폴더에서 실행한다.

### 1. 라이브러리 설치

```powershell
if (-not (Test-Path .\venv)) { py -3.14 -m venv venv }
.\venv\Scripts\python.exe -V
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. 데이터베이스 준비

MySQL 서버를 실행하고 접속 가능한 계정과 데이터베이스를 준비한다.

- 신규 설치 또는 기존 DB 변경 전 [마이그레이션 사전 점검 SQL](scripts/check_migration_readiness.sql)의 해당 구역만 실행하고 결과를 확인한다. 신규 설치는 대상 DB에 테이블·뷰 등 객체가 없어야 한다.
- 기존 데이터베이스를 사용하는 경우 현재 스키마와 마이그레이션 적용 상태를 확인한다. 003 등으로 국가명 UNIQUE가 이미 존재하면 010을 그대로 실행하지 않는다.
- 신규 데이터베이스는 비어 있는 대상 DB를 선택하고 다음 SQL을 순서대로 실행한다: [baseline_009.sql](migrations/baseline_009.sql) → [010_add_country_name_unique.sql](migrations/010_add_country_name_unique.sql) → [011_add_trip_is_deleted_constraints.sql](migrations/011_add_trip_is_deleted_constraints.sql) → [012_calendar_visibility.sql](migrations/012_calendar_visibility.sql) → [013_visit_count_views.sql](migrations/013_visit_count_views.sql) → [014_visit_scores.sql](migrations/014_visit_scores.sql) → [015_city_order.sql](migrations/015_city_order.sql) → [016_visit_details.sql](migrations/016_visit_details.sql). 이후 추가되는 변경분은 번호 순으로 적용한다.
- 기준 스키마는 데이터 없는 구조만 생성한다. 지역 마스터는 승인된 ID와 영문·한글 이름으로 별도 등록하고, 여행 데이터는 필요한 경우 별도 복원한다. 지역 ID는 자동 증가하지 않는다.
- 기존 000~009 SQL은 `migrations/archive/`에 보관하며 신규 설치 시 재실행하지 않는다.
- 011까지 적용된 DB는 앱 업데이트 전에 쓰기를 중지하고 [백업·복원 확인](docs/database.md)과 사전 점검 B-4를 마친 후 공통 012를 한 번 실행한다. 012 없이 새 앱을 실행하면 달력과 여행 등록·수정이 실패한다.
- 012 적용 후 [사전 점검 B-5](scripts/check_migration_readiness.sql)에서 두 VIEW 이름과 충돌하는 객체가 없는지 확인하고 013을 적용한다. 일부만 생성되면 [013 복구 절차](docs/database.md#013-적용과-복구)를 따른다. 국가·도시 목록, 상세, 검색 및 정렬은 013 뷰의 방문 횟수를 사용한다. 수동 횟수는 이관하거나 합산하지 않는다.
- 평가 기능을 사용하는 앱은 014가 필요하다. 013 적용 후 [사전 점검 D](scripts/check_migration_readiness.sql)와 [014 적용 및 복구 절차](docs/database.md#014-방문-평가-적용과-복구)를 확인한다.
- 기존 개인 DB의 일회성 여행 기록 이관은 2026-12-15 완료했다. [이관 SQL 보관본](scripts/archive/once_hide_life_trip.sql)은 이력 및 임시 스키마 테스트 전용이며 실제 DB에서 재실행하지 않는다. 신규 설치에서는 공통 016까지 적용한다. 자세한 내용은 [DB 문서](docs/database.md)를 참고한다.
- 방문 도시 메모와 외부 링크에는 016이 필요하다. 015 적용 후 [사전 점검 F](scripts/check_migration_readiness.sql)와 [적용 및 복구 절차](docs/database.md#016-방문-도시-메모와-외부-링크)를 확인한다.
- 방문 도시 순서 편집에는 015가 필요하다. 014 적용 후 [사전 점검 E](scripts/check_migration_readiness.sql)와 [015 적용 및 복구 절차](docs/database.md#015-방문-도시-순서)를 확인한다.
- 기존 데이터베이스에 초기화 SQL이나 마이그레이션을 일괄 재실행하지 않는다. 변경 전에 반드시 백업한다.

자세한 내용은 [데이터베이스 구조](docs/database.md)와 [변경 이력](docs/changelog.md)을 참고한다. 문서의 적용 기록과 실제 데이터베이스 상태가 다를 수 있으므로 실행 전에 확인한다.

### 3. DB 접속 정보 설정

```powershell
Copy-Item .env.example .env
```

이미 `.env` 파일이 있다면 복사하지 않고 기존 파일을 수정한다. 프로젝트 최상위의 `.env` 파일에 실제 접속 정보를 입력한다.

| 환경변수 | 설명 |
| --- | --- |
| `DB_HOST` | MySQL 서버 주소 |
| `DB_USER` | MySQL 접속 계정 |
| `DB_PASSWORD` | MySQL 접속 비밀번호 |
| `DB_NAME` | 데이터베이스 이름 |

네 가지 값은 모두 필수이다. 실제 접속 정보가 담긴 `.env`는 Git에 올리지 않는다.

### 4. 웹 서버 실행

```powershell
.\venv\Scripts\python.exe .\app.py
```

웹 브라우저에서 [http://127.0.0.1:5000](http://127.0.0.1:5000)에 접속한다. 서버를 종료할 때는 PowerShell에서 Ctrl+C를 누른다.

## 화면 구성

| 화면 | 경로 |
| --- | --- |
| 홈 | `/` |
| 여행 기록 검색 | `/travel` |
| 만년 달력 | `/calendar` |
| 국가 관리 | `/countries` |
| 도시 관리 | `/locations` |
| 여행 관리 | `/trips` |

## 테스트

전체 검증은 [격리 회귀 실행 절차](docs/020/06-testing.md#격리-회귀-실행)에 따라 `python -B tests/run_regression.py --mode 018-full`로 실행한다. 아래 개별 명령은 부분 검사다. 현행 앱은 018 단일 경로로 실행하며 [DB 호환 조건과 검토 전용 절차](docs/020/07-operations.md)를 먼저 확인한다. Python 테스트 의존성은 `requirements-test.txt`, Node 브라우저 테스트 의존성은 `package.json`과 `pnpm-lock.yaml`에서 관리한다.

프로젝트 폴더에서 다음 명령으로 자동화 테스트를 실행한다.

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```

테스트에서도 애플리케이션을 불러오므로 DB 환경변수 설정이 필요하다. 국가·도시·여행 관리, 검색, 달력 등을 검사하며, DB 연결을 모의 객체로 대체하는 테스트가 포함되어 있다. 실제 MySQL 연동 및 브라우저 화면 동작은 별도로 확인한다.

방문 저장과 만년달력의 MySQL 통합 테스트는 Python 3.11 이상(`sys.exception()` 사용)과 별도 MySQL 테스트 서버 또는 테스트 전용 계정이 필요하다. 테스트는 `DB_HOST`, `DB_USER`, `DB_PASSWORD` 설정을 사용하며 해당 계정에는 임시 스키마 생성·삭제(`CREATE DATABASE`, `DROP DATABASE`)와 스키마 내부 마이그레이션 및 데이터 조회·변경에 필요한 권한이 있어야 한다. 운영·개인 데이터베이스에 광범위한 권한을 추가하지 않는다.

테스트는 명시적으로 활성화한 경우에만 테스트 메서드마다 임의 이름의 `travel_visit_test_*` 스키마를 생성하고 마이그레이션과 테스트 데이터를 적용한 뒤 해당 스키마를 삭제한다. 생성 직후 정리 작업을 등록하므로 마이그레이션이나 검증이 실패해도 다음 테스트와 스키마를 공유하지 않는다. 기존 `DB_NAME` 스키마에는 테스트 데이터를 입력하지 않는다. 기본 실행에서는 통합 테스트를 건너뛴다. PowerShell에서 다음과 같이 실행한다.

```powershell
$env:TRAVEL_TEST_MYSQL = '1'
.\venv\Scripts\python.exe -m unittest discover -s tests -p test_visit_mysql.py -v
Remove-Item Env:TRAVEL_TEST_MYSQL
```

### 013 방문 횟수 VIEW 통합 테스트

Windows에서 Python 3.11 이상과 MySQL 서버 및 클라이언트 실행 파일(`mysqld.exe`, `mysql.exe`, `mysqladmin.exe`)이 필요하다. 프로젝트 루트에서 설치 경로에 맞춰 PowerShell로 실행한다.

```powershell
$env:TRAVEL_TEST_MYSQL_BIN = 'C:\Program Files\MySQL\MySQL Server 9.7\bin'
try {
    .\venv\Scripts\python.exe tests/test_visit_count_views.py -v
} finally {
    Remove-Item Env:TRAVEL_TEST_MYSQL_BIN
}
```

각 테스트는 임시 데이터 디렉터리와 고유한 Windows 명명된 파이프를 사용하며 TCP 연결을 끈다. 앱 DB 설정과 `TRAVEL_TEST_MYSQL`은 사용하지 않는다. Windows가 아니거나 경로 변수가 없으면 건너뛴다. 두 통합 테스트와 출력 검증 단위 테스트가 모두 실행되어 `OK`인지 확인한다.

Windows의 mysql.exe가 성공 코드와 빈 표준 출력을 반환한 사례가 있어 `--unbuffered`로 실행하고 임시 파일에서 결과를 읽는다. 각 SQL 배치의 마지막에 고유한 완료 표시를 확인한다. 완료 표시 누락이나 종료 코드 오류는 재시도 없이 실패로 처리하며 종료 코드와 표준 출력·오류를 함께 기록한다. 마스터는 013 적용 직전에 국가 4행과 도시 4행의 키를 확인하고 두 번의 롤백 후 모든 컬럼을 원본과 비교한다.

## 프로젝트 구성

| 파일 및 폴더 | 역할 |
| --- | --- |
| `app.py` | 웹 애플리케이션 및 요청 처리 |
| `calendar_view.py` | 만년 달력 데이터 처리 |
| `config.py` | DB 환경변수 설정 |
| `db.py` | MySQL 연결 |
| `templates/` | 화면 템플릿 |
| `static/` | CSS, JavaScript 및 이미지 |
| `migrations/` | 신규 설치 기준 스키마 및 후속 변경 SQL |
| `migrations/archive/` | 기존 000~009 및 롤백 SQL 보관 |
| `scripts/` | 데이터 점검용 SQL |
| `tests/` | 자동화 테스트 |
| `docs/` | 요구사항 및 개발 문서 |
| `requirements.txt` | Python 라이브러리 목록 |
| `.env.example` | 환경변수 설정 예시 |

## 관련 문서

- [요구사항](docs/requirements.md)
- [데이터베이스 구조](docs/database.md)
- [데이터 입력 기준](docs/data-entry.md)
- [변경 이력](docs/changelog.md)

## 운영 및 보안 유의사항

- 실제 DB 접속 정보는 로컬 환경변수로 관리한다.
- 현재 Flask 개발 서버 및 디버그 모드를 사용하므로 외부에 공개하는 운영 환경에는 그대로 배포하지 않는다.
- DB 변경 작업은 백업 및 실제 적용 상태 확인 후 진행한다.

### 018 전환 이력

지도 키와 격리 마이그레이션, 전환 게이트, 독립 검증 절차: [018 구현 인계](docs/018-implementation.md). 이 문서의 구형 실행 플래그는 과거 절차다. 현행 앱은 미전환 DB를 자동 변환하지 않는다.
