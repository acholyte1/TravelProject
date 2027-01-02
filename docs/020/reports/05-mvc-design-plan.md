# 020 5단계 · MVC 상세 설계서

|구분|내용|
|---|---|
|분석 기준|refactor/020-04-legacy-cleanup · `b0efe6974469e6f8ce1f093549993fd0ac2b1721`|
|설계 브랜치|refactor/020-05-mvc-design|
|상태|5단계 설계 최종 승인 및 종료 · 6단계 구현 착수는 별도 승인 대기|
|근거|[C 쓰기 결합·L 프런트 집중](../16-debt.md) · [4단계 종료](04-legacy-cleanup.md#phase4-close) · [테스트 가이드](../06-testing.md) · [020 목차](../00-index.md)|

[1 현행](#now) · [2 목표](#target) · [3 요청과 함수](#contracts) · [4 트랜잭션](#locks) · [5 화면 코드](#front) · [6 화면 추적](#trace) · [7 구현 순서](#steps) · [8 회귀와 복구](#tests) · [부록 함수 이동표](#functions)

<a id="phase5-close"></a>
## 5단계 최종 승인 및 종료

사용자 통보에 따라 잼민이의 조건부 승인 해제와 최종 승인, 챗의 최종 승인을 기록한다. R1~R6은 설계 검토에서 모두 해소됐으며 독립 설계 리뷰를 종료한다. 승인 범위는 C의 서버 책임 분리와 L의 화면 코드 분리 설계 및 검증 계획이다. 제품·테스트 코드 변경, main 병합, 6단계 착수는 별도 승인 대상이다.

|항목|최종 판정과 근거|
|---|---|
|R1|해소 · 2.1~2.3절, 7절. 통계 조회의 단일 구현 위치와 gate의 기존 import 경로, 6-2·6-4 전후 의존 관계를 명시했다.|
|R2|해소 · 8.2~8.2.1절. 모의 패치 전환과 호출 횟수, 비의도적 연결 차단 및 실제 격리 MySQL 검증을 구분했다.|
|R3|해소 · 3.2~3.3절, 부록 A. 본문과 부록의 함수명·소유 모듈·목표 호출 경로를 통일했다.|
|R4|해소 · 4.1~4.4절. 분기별 HTTP 응답과 commit·rollback·close 순서, 최종 행 비교 기준을 작성했다.|
|R5|해소 · 3.3절, 6.1절. visits를 추가 분할하지 않고 내부 역할과 화면에서 DB까지 추적하는 안내서 갱신 순서를 정했다.|
|R6|해소 · 5.3절, 7절. JS 동작·화면 캡처·계산된 CSS의 자동 비교 기준과 복구 절차를 정했다.|

<a id="phase5-risks"></a>
### 검증 제한과 구현 단계 잔여 위험

5단계에서는 기준 소스의 최상위 함수 120개, Flask 화면 함수 25개와 URL 규칙 27개를 설계서에 정적으로 대조했다. 새 모듈을 실행하거나 DB에 접속하지 않았고 회귀·결함 주입·화면 비교도 수행하지 않았다. 304회, 고정 조건 171개, 자동 조합 16개, 독립 Edge 4종과 실행기 검사 5건은 [4단계 검증 이력](04-legacy-cleanup.md#phase4-close)에서 인계받은 보존 기준이다.

|시점|구현 시 확인할 위험과 중단 기준|
|---|---|
|6-0~6-2|동적 import나 옛 패치가 실제 호출을 놓칠 수 있다. 원본 호출 수를 기록하고 새 프로세스에서 gate·웹의 로딩 순서를 바꿔 본다. 잘못된 모듈 로딩, 모의 시험에서의 실연결, 통합 시험에서의 실제 SQL 누락은 모두 중단 사유다.|
|6-3~6-6|같은 HTTP 응답에서도 잠금 순서나 거래 종료가 달라질 수 있다. 두 연결의 실제 잠금 대기와 별도 연결의 최종 행을 4.4절과 대조한다. 부분 저장·무단 재시도·검토 취소 누락이 있으면 해당 묶음을 복구한다.|
|7단계|공유 상태·이벤트 중복·CSS 적용 순서와 브라우저 환경 차이가 화면 비교에 영향을 줄 수 있다. 기준 화면의 재현성을 먼저 확인하고 설명되지 않는 동작·스타일 차이 또는 비교 누락 시 진행을 멈춘다.|

[Q1~Q4 및 기존 기술 부채](../16-debt.md)의 상태와 우선순위는 변경하지 않는다. C·L의 실제 개선 여부는 구현 후 검증한다. 최초 Edge 달력 간헐 실패의 원인은 미확정이며 [두 Edge 검사의 오류 은폐 위험](../16-debt.md#edge-diagnostics)도 계속 추적한다.

**핵심 결정** — 한 번의 저장을 끝까지 책임지는 함수를 먼저 정한다. Flask 요청 해석과 응답은 Controller, 저장 여부와 순서는 Service, SQL과 행 반환은 Repository, 화면과 이벤트는 View가 맡는다. 사용자가 국가 방문을 추가해도, 검토 확인창에서 취소해도, 저장 결과와 응답은 지금과 같아야 한다. 변경의 단위는 파일 수가 아니라 실제로 한 번에 검증할 수 있는 요청 한 묶음이다.

<a id="now"></a>
## 1. 현행 구조와 분리 이유

기준 커밋의 소스를 정적으로 조사했다. 아래의 현행 동작·수치는 직접 확인한 사실이다. 새 파일명, 메서드명, 단계와 검증 절차는 승인된 설계에 해당한다. 과거 사전 분석의 017 분기와 당시 행 번호는 이 설계의 기준으로 사용하지 않는다.

- 루트 Python 10개 파일, 최상위 함수 120개. [app.py](../../../app.py)는 2,698행, 함수 63개다. 화면 함수 25개에 URL 규칙 27개가 등록된다. 국가·도시 이름 확인 함수에 각각 추가와 수정 URL이 있다. Flask 자동 static, HEAD·OPTIONS는 이 집계에서 제외했다.
- C의 핵심은 한 함수에서 입출력과 저장 판단이 섞이는 점이다. 함수 정의부터 마지막 문장까지 trip_detail 240행, trip_locations 283행, travel_search 200행, edit_country 163행, edit_location 151행이다. 예를 들어 도시 방문은 방문 행을 고친 뒤에도 검토 후보가 나오면 취소해야 한다. SQL을 개별 저장 함수로 잘못 떼면 메모와 링크만 일부 남을 수 있다.
- L은 [trip-detail.js](../../../static/js/trip-detail.js) 610행의 공유 상태와 [travel.css](../../../static/css/travel.css) 979행의 공용·탐색기 규칙 혼재다. [travel.js](../../../static/js/travel.js) 422행도 검색 순서와 선택 상태를 표시 코드가 함께 사용한다.
- 실행은 app.py의 Flask 객체 등록과 직접 실행부에서 시작한다. config.py의 설정, db.py의 연결 확인, 요청 훅, 라우트, 템플릿 및 정적 자산을 사용한다. DB 검사는 연결을 구할 때 수행된다. 화면마다 별도 애플리케이션을 만들지 않는다.

```mermaid
flowchart LR
  B[브라우저] --> A[app.py 요청 훅과 라우트]
  A --> V[Jinja 템플릿과 JSON]
  V --> B
  A --> D[db.py 연결과 검사]
  D --> M[(MySQL)]
  D --> X[scripts/migrate_018_expand.py 검사 정의]
  A -->|직접 SQL| M
  A --> R[review_018.py]
  A --> T[dashboard_018.py]
  R --> T
  T --> H[dashboard.py]
  R --> P[purpose_018.py]
  T --> P
  A --> K[calendar_view.py]
  A --> U[trip_urls.py]
  U --> L[visit_details.py]
  A --> L
  Y[scripts/migrate_018_data.py] --> P
  G[scripts/migrate_018.py gate] --> R
  G --> T
```

그림의 직접 SQL은 db.py에서 받은 연결을 사용한다. review_018.load_reviews가 dashboard_018.load_dashboard에 의존하고 trip_urls가 visit_details의 digest·validate_link를 사용한다. purpose_018.classify_parent는 마이그레이션도 호출하므로 경로를 유지한다. 구형 재현용 아카이브는 현행 제품의 의존성에서 제외한다.

<a id="target"></a>
## 2. 변경 전후 구조와 책임

### 2.1 파일 배치

```text
현재
├─ app.py  config.py  db.py
├─ dashboard.py  dashboard_018.py  calendar_view.py  purpose_018.py
├─ review_018.py  trip_urls.py  visit_details.py
├─ templates/  static/{js,css}/
└─ tests/  scripts/  migrations/  docs/

목표 (중괄호 안은 각각의 파일)
├─ app.py  config.py  db.py
├─ controllers/{__init__,inputs,explore,masters,trips,visits,stats}.py
├─ services/{__init__,periods,explore,masters,trips,visits,stats,reviews}.py
├─ repositories/{__init__,explore,masters,trips,visits,links,locks,stats,reviews}.py
├─ dashboard.py  dashboard_018.py  calendar_view.py  purpose_018.py
├─ review_018.py  trip_urls.py  visit_details.py
├─ templates/                         기존 경로, 정적 파일 참조만 조정
├─ static/js/                         기존 진입점 + trip-order.js, trip-rating.js,
│                                     trip-notes.js, travel-render.js
├─ static/css/                        기존 파일 + travel-base.css, travel-responsive.css
└─ tests/  scripts/  migrations/  docs/    경로 유지
```

**마이그레이션이 사용하는 공개 경로** — [scripts/migrate_018.py 12~64행](../../../scripts/migrate_018.py)의 gate는 함수 안에서 dashboard_018.load_dashboard와 review_018.prepare_reviews를 가져와 prepare_reviews(load_dashboard(cur))로 호출한다. review_018.py에는 순수 계산인 prepare_reviews를 남긴다. dashboard_018.py는 SQL 구현을 R.stats로 옮긴 뒤 `from repositories.stats import load_dashboard`로 기존 이름을 계속 제공한다. R.stats는 dashboard_018과 app·db·config를 불러오지 않고 전달받은 커서만 쓴다. 이렇게 해야 전환 도구가 앱의 DB 가드나 환경 초기화에 의존하지 않는다. 6-2와 6-4에서 새 프로세스로 두 기존 import와 전환 전·후 gate의 종료 코드 및 후보 수를 확인한다. 마이그레이션 스크립트와 이력은 수정하지 않는다.

review_018.py의 나머지 검토 실행 코드는 services/reviews.py와 repositories/reviews.py로 이동한다. 다른 루트 계산 모듈은 위치만 옮기는 비용을 피한다. dashboard_018.py와 두 URL 모듈에서는 SQL 부분만 걷어낸다. __init__.py는 비워 두고 자동 탐색과 등록 부작용을 두지 않는다. 새 ORM, 공통 CRUD 부모 클래스, 전역 연결 저장소, DI 프레임워크, 별도 빌드 도구를 도입하지 않는다.

### 2.2 호출 방향

```mermaid
flowchart TD
  A[app.py 등록과 공통 훅] --> C[Controller]
  C -->|일반 값과 중복 보존 입력| S[Service]
  S -->|동일 연결의 커서| R[Repository]
  S --> D[db.get_connection]
  S --> P[기존 계산 모듈]
  R --> M[(MySQL)]
  S -. 판단 결과 .-> C
  C --> V[View 또는 JSON 및 리다이렉트]
```

|소유자|담당|넘기지 말아야 할 책임|
|---|---|---|
|app.py|Flask 객체, URL 등록, 필터·문맥·요청 전후 처리와 오류 핸들러|SQL, 화면별 업무 분기|
|Controller(C)|경로·쿼리·본문·헤더 읽기, 입력 형식 오류, 호출할 동작 결정, 템플릿 인자·HTTP 변환|커서 생성, 저장 확정, 잠금|
|Service(S)|업무 규칙과 실행 순서, 한 동작의 연결·거래 종료, 재표시 자료와 확인 결과|Flask request·abort·render_template·url_for, SQL 문자열|
|Repository(R)|전달받은 커서로 SQL 실행, 결과·행 수·생성 ID 반환|새 연결, commit·rollback·close, 사용자 문구·HTTP 판단|
|View|Jinja·HTML·CSS·JS, 사용자 입력·확인·오류 표시|저장 승인 판단, 서버 규칙의 독자적 재구현|

Model은 기존의 데이터 행, 업무 계산과 DB 접근으로 구성한다. 테이블마다 별도 모델 클래스를 만들지 않는다. 예외는 db.py의 **연결 준비**다. 스키마 검사와 초기 rollback은 그대로 두고 업무 거래와 섞지 않는다. Repository가 다른 Service를 호출하지 않는다. 호출 순서는 S.trips 또는 S.visits → S.reviews → R.stats/R.reviews로 고정한다. 목적·기간 계산은 상위 모듈을 import하지 않는다.

**Flask 등록** — app.py에서 기존 app 객체를 유지하고 이동한 라우트 함수를 `app.add_url_rule(rule, endpoint=기존이름, view_func=함수, methods=기존목록)`으로 한 번씩 등록한다. 기존 데코레이터에서 경로·변환기·순서·기본 GET을 옮기고 이름 확인 URL 두 쌍은 같은 함수 객체를 쓴다. Blueprint 접두사나 새 앱 팩토리는 필요 없다. app.py를 하위 모듈에서 역으로 import하지 않는다. 요청 훅 순서 review_only_018 → reject_new_special_dates와 예외 허용 endpoint static·review_visits_018, 503 유지보수 화면, purpose_context, average_score 필터, 400·404·405·500 처리, invalidate_failed_schema를 유지한다. 공유 표시 함수 format_average_score는 app.py의 필터 등록 이름을 유지하되 구현을 controllers/inputs.py로 옮겨 탐색기 JSON과 필터가 함께 사용한다. 이 파일은 Flask 입출력 변환만 담당한다.

### 2.3 R1 · 6-2와 6-4의 import 경계

**구현은 하나다.** 6-2에서 [dashboard_018.py 13~40행](../../../dashboard_018.py)의 조회 본문을 `repositories/stats.py::load_dashboard(cursor)`로 한 번만 옮긴다. R.stats는 이 파일의 약칭이다. 기존 dashboard_018.py에는 `from repositories.stats import load_dashboard`만 추가해 이름을 다시 제공한다. 함수 복사, 래퍼, 실패 시 옛 구현으로 돌아가는 분기, 별도 검토용 SELECT 묶음은 두지 않는다. **순수 계산 prepare_reviews(data)는 계속 review_018.py:6에 있다.** 이 두 이름은 [gate() 12~17, 64행](../../../scripts/migrate_018.py)의 유지 계약이다.

아래 화살표는 왼쪽 모듈이 오른쪽을 가져오는 방향이다. *는 구현 위치, 점선은 함수 내부 import다. 통계·검토에 관련된 간선만 표시했다.

```mermaid
flowchart TD
  subgraph B["6-2 전 · 기준본"]
    B1[app] -.-> B2["dashboard_018.load_dashboard *"]
    B1 -.-> B3[review_018]
    B3 --> B2
    B4[gate] -.-> B2
    B4 -.-> B3
  end
  subgraph M["6-2 후 · 6-4 전"]
    M1[controllers.stats] --> M2[services.stats]
    M2 --> M3["repositories.stats.load_dashboard *"]
    M2 --> M4[dashboard_018]
    M4 --> M3
    M5[gate] -.-> M4
    M5 -.-> M6[review_018]
    M6 --> M3
    M7[app의 미이동 검토 경로] -.-> M6
  end
  subgraph F["6-4 후"]
    F1[controllers.stats] --> F2[services.stats]
    F2 --> F3["repositories.stats.load_dashboard *"]
    F2 --> F4[dashboard_018]
    F4 --> F3
    F5[gate] -.-> F4
    F5 -.-> F6["review_018.prepare_reviews *"]
    F1 --> F7[services.reviews]
    F7 --> F6
    F7 --> F3
    F7 --> F8[repositories.reviews]
    F9[services.trips 및 미이동 방문 경로] --> F7
    F9 --> F8
  end
```

- **6-2**에서는 dashboard_page만 통계 C로 먼저 옮긴다. 검토 GET과 POST는 같은 endpoint이므로 6-4까지 app.py에 함께 둔다. review_018.load_reviews는 `from repositories import stats` 후 `stats.load_dashboard(cursor)`를 조회한다. 기존 review_018.prepare_reviews 호출은 그대로다. 6-3은 이 그래프를 변경하지 않는다.
- **6-4**에서 review_visits_018의 두 메서드를 함께 C.stats로 옮긴다. S.reviews.load_reviews는 R.stats 조회 후 review_018.prepare_reviews(data)를 호출한다. 미이동 app.py의 방문 쓰기도 옛 review_018의 저장 함수 대신 S.reviews의 검토 판정과 R.reviews의 무효화 SQL을 호출한다. 6-5에서 이 호출자를 S.visits로 이전한다. review_018 → services.reviews 역참조를 만들지 않는다.
- **호출 형태**는 새 코드에서 모듈 속성 조회를 사용한다. S.stats.dashboard는 R.stats.load_dashboard(cursor) 뒤 기존 dashboard_018.build_dashboard를 호출한다. S.reviews와 gate는 전달받은 커서의 현재 거래를 사용한다. R.stats는 SELECT 순서·별칭·반환 키를 유지하며 격리 수준 설정, commit, rollback, close를 하지 않는다.
- **단계별 확인** — 기준 및 각 경계에서 새 프로세스로 gate 우선, 웹 우선 두 순서로 불러온다. 6-2 이후 원본 상태에서 `dashboard_018.load_dashboard is repositories.stats.load_dashboard`와 실제 모듈 경로, 함수 정의 1곳, 이미 열린 커서를 쓰는 gate 함수 단독 호출 시 app·db·config의 신규 로딩 및 추가 연결 0건(설정을 읽는 CLI main과 구별)을 확인한다. gate가 조회에 도달하는 준비된 격리 자료에서 기존 커서로 조회·prepare_reviews 각 1회와 후보·차단 사유·종료 코드 일치를 확인한다. 조기 반환 자료는 원래 호출 수를 따른다. gate가 가져오는 별칭은 dashboard_018에서, 서비스가 읽는 속성은 repositories.stats에서 따로 관측한다. 한쪽의 패치가 다른 쪽에 자동 반영된다고 가정하지 않는다. import 실패·순환·복제·다른 커서 사용 시 해당 단계에서 중단한다.

<a id="contracts"></a>
## 3. 요청별 세부 계약

### 3.1 입력과 반환

1. C.inputs에서 detail_submission, trip_modal_context, detail_filter_ids, travel_filter_ids를 공유한다. 원본 쿼리와 폼을 단일 값 dict로 평탄화하지 않는다. 예를 들어 폼을 `{k: form.getlist(k) for k in form}`로 복사한다면 키 없음·빈 문자열·중복을 구별하는 읽기 연산도 함께 옮긴다. 현재 첫 값·정수 변환 실패·getlist 동작을 그대로 대조한다. 복잡한 파서에는 복사된 MultiDict의 get/getlist 계약을 그대로 사용할 수 있다. Flask 전역 프록시나 실제 요청 객체는 넘기지 않는다.
2. C가 경로 ID와 입력을 S에 넘긴다. S는 단순 조회에는 기존 행·목록을 돌려준다. 분기가 많은 저장은 동작별 결과 종류와 해당 자료만 반환한다. 예시로 saved에는 ID·점수, invalid에는 오류·재표시 값, confirm에는 기존 후보와 토큰, conflict에는 사유를 둔다. 결과 종류는 내부 구분용이다. 새 JSON 키나 일괄 상태 코드를 만들지 않는다. 확인 문구·이동 경로·모달 복원 값은 C에서 조립한다.
3. C가 응답을 만든다. 일반·모달·X-Trip-Detail=1·JSON을 구분하고 성공 시 200 JSON, 204 빈 응답, 302·303 Location의 기존 차이를 보존한다. URL 생성이나 유효성 확인이 지금 commit 전에 실패할 수 있는 경로는 주의한다. 예컨대 add_country의 lastrowid 기반 모달 URL은 확정 전에 만들어진다. 이 경우에만 C가 넘긴 좁은 URL 생성 함수를 S가 ID를 얻은 직후 호출해 실패 시 확정되지 않게 한다. 임의로 모든 응답 생성을 거래 안으로 당기지 않는다.
4. 일반 폼의 오류 재표시에는 기존 입력·선택지·목록·페이지 번호가 필요하다. 잠금 중 같은 연결로 읽던 재표시 자료를 따로 조회하지 않는다. 반대로 잠금 실패 시 새 연결로 다시 읽는 경로를 같은 연결로 합치지 않는다.

**요청 의존성 제거 예** — 현재 visit_purpose_input은 request.form을 직접 읽는다. C가 키의 존재 여부와 원시 값을 넘기고 S가 키 부재 시에만 기존 목적을 사용한다. 명시적으로 제출한 빈 값은 purpose(..., nullable=True)의 기존 처리를 거친다. 생략과 빈 값을 모두 기존 목적으로 바꾸는 표현은 쓰지 않는다. calendar_visibility·master_018_values·check_018_reviews도 입력을 인자로 받도록 바꾸되 검증 순서, 중복 입력 처리, 확인 전 취소 위치를 유지한다.

### 3.2 라우트 내부에서 새로 추출할 동작

표의 C는 부록 A의 기존 endpoint를 유지한다. S와 R의 이름은 부록 A와 동일한 설계상 이름이다. S 안에서 기존 검증 순서를 유지하고 R은 한 번에 사용하는 조회 묶음까지 허용한다. 단순 화면 home·travel은 C가 바로 렌더링한다.

|기존 endpoint|목표 호출 경로 (부록 A와 동일)|보존할 결과|
|---|---|---|
|home|C.explore.home → index.html|기존 첫 화면|
|travel|C.explore.travel → travel.html|탐색기 HTML|
|dashboard_page|C.stats.dashboard_page → S.stats.dashboard → R.stats.load_dashboard, dashboard_018.build_dashboard|필터와 연도 선택, 조회 오류 화면 503, 전체·부분 응답과 Cache-Control no-store|
|review_visits_018|C.stats.review_visits_018 → S.reviews.list_candidates / S.reviews.decide → S.reviews.load_reviews, S.reviews.save_review|검토 전용에서도 접근, GET 후보, POST 303·409·422|
|calendar_page|C.explore.calendar_page → S.explore.month → R.explore.fetch_calendar_rows, calendar_view.build_month|한국 시각 기본값, 2000년 월 길이로 2월 29일 허용, 날짜 오류 400, 조회 실패 시 기존 빈 자료와 안내 503|
|travel_options|C.explore.travel_options → S.explore.options → R.explore.load_options|범위별 필터 관계, 점수·ID 오류 400, SQL 실패 503, 응답 필드·순서|
|travel_search|C.explore.travel_search → S.explore.search → R.explore.resolve_country_ids, R.explore.search_records|범위별 필터 관계, 점수·ID 오류 400, SQL 실패 503, 응답 필드·순서|
|countries|C.masters.countries → S.masters.list_countries → R.masters.fetch_country_page|검색·정렬·페이지·점수·희망 상태·모달 인자|
|locations|C.masters.locations → S.masters.list_locations → R.masters.fetch_location_page|검색·정렬·페이지·점수·희망 상태·모달 인자|
|check_country_name|C.masters.check_country_name → S.masters.check_name → R.masters.country_name_exists|편집 자신 제외, 국가 내 도시 범위, duplicate JSON. 저장 시 재검사|
|check_location_name|C.masters.check_location_name → S.masters.check_name → R.masters.location_name_exists|편집 자신 제외, 국가 내 도시 범위, duplicate JSON. 저장 시 재검사|
|add_country|C.masters.add_country → S.masters.country_form / S.masters.save_country → R.masters.insert_country|지역·지도 코드·PICK 검증, 기존 unlimited_visit_yn 보존, 국가 상세와 _cities 부분 응답|
|edit_country|C.masters.edit_country → S.masters.country_form / S.masters.save_country → R.masters.load_country, R.masters.update_country, R.masters.fetch_linked_trips, R.masters.fetch_cities|지역·지도 코드·PICK 검증, 기존 unlimited_visit_yn 보존, 국가 상세와 _cities 부분 응답|
|add_location|C.masters.add_location → S.masters.location_form / S.masters.save_location → R.masters.insert_location|소속 국가·지역·중복 검증 순서와 목록 복귀|
|edit_location|C.masters.edit_location → S.masters.location_form / S.masters.save_location → R.masters.load_location, R.masters.update_location|소속 국가·지역·중복 검증 순서와 목록 복귀|
|trips|C.trips.trips → S.trips.list_trips → R.trips.fetch_trips|여행 목적·날짜·달력 공개·메모, 수정 확인, 논리 삭제와 모달 삭제 204|
|add_trip|C.trips.add_trip → S.trips.create_trip → R.trips.insert_trip|여행 목적·날짜·달력 공개·메모, 수정 확인, 논리 삭제와 모달 삭제 204|
|edit_trip|C.trips.edit_trip → S.trips.edit_trip → R.trips.get_trip, R.trips.update_trip|여행 목적·날짜·달력 공개·메모, 수정 확인, 논리 삭제와 모달 삭제 204|
|delete_trip|C.trips.delete_trip → S.trips.delete_trip → R.trips.lock_trip, R.trips.mark_deleted|여행 목적·날짜·달력 공개·메모, 수정 확인, 논리 삭제와 모달 삭제 204|
|trip_detail|C.visits.trip_detail → S.visits.read_detail → R.trips.get_trip → 저장 시 S.visits.save_country_visit → R.visits.insert_country_visit / R.visits.update_country_visit, 조회·재표시 시 R.visits.load_timeline|국가 회차·미배정 도시·여행 링크·순서 버전·오류 입력 재표시|
|trip_locations|C.visits.trip_locations → S.visits.read_locations → 저장 시 R.trips.lock_visit_trip → R.visits.get_trip_country, R.visits.list_parents → 저장 시 S.visits.save_city_visit → R.visits.insert_city_visit / R.visits.update_city_visit, R.visits.update_memo, R.links.save_urls|부모 선택, 도시 교체와 점수 확인, 메모·날짜별 링크 동시 저장|
|score_visit|C.visits.score_visit → S.visits.save_score → R.trips.lock_visit_trip, R.visits.lock_visit, R.visits.write_score|점수 삭제와 희망 거부, 순서 그룹과 버전 검증|
|save_city_order|C.visits.save_city_order → S.visits.reorder → R.trips.lock_visit_trip, R.visits.load_timeline, R.visits.update_order|점수 삭제와 희망 거부, 순서 그룹과 버전 검증|
|delete_trip_visit|C.visits.delete_trip_visit → S.visits.delete_visit → R.trips.lock_visit_trip, R.visits.get_destination, R.visits.get_score, R.visits.delete_visit|평가·상세 버전 재확인, 하위 도시 귀속, 영향 행 수|
|update_trip_urls|C.visits.update_trip_urls → S.visits.replace_trip_urls → R.trips.lock_trip, S.visits.load_trip_urls, R.links.save_trip_urls|빈 배열의 전체 삭제 의미, ID 소유권, 제목·순서·버전|

**분리 예외와 의존성** — R.trips에 get_trip과 lock_trip을 두어 S.visits에서도 같은 부모 선택 조건을 이용한다. 원본이 서로 다른 열·커서 타입을 요구하면 별도 SQL로 유지한다. R.locks는 begin_018_write와 대상 잠금 전용이다. S.visits.load_details는 빈 목록이면 조회하지 않는다. R.links.fetch_visit_urls의 결과를 기존 방문 행에 붙이고 날짜를 ISO 문자열로 바꾼다. trip_location_id·location_id·location_in·location_out·sort_order·memo·urls 순서로 digest를 만들어 version을 채운다. 목록 보강 효과와 누락 필드를 유지한다. S.visits.load_trip_urls(cursor, trip_id)는 R.links.fetch_trip_urls가 반환한 기존 순서의 행으로 digest([trip_id, rows])를 계산해 (rows, version)을 돌려준다. test_trip_urls의 직접 import와 읽기 후 대기 패치 역시 이 함수를 가리킨다. S.reviews는 review_018.prepare_reviews를 호출해 load_reviews·verify_*의 후보 판정을, R.reviews는 결정의 삭제·저장·재검토 SQL을 담당한다. verify_reviews의 matches·key 콜백은 검토 함수 내부에 남긴다. 여행·방문 저장 중 호출된 검토 함수는 커서만 빌리며 독립 거래를 열지 않는다.

travel_search의 score_bound는 입력 변환, placeholders는 R.explore로 보낸다. SQL 조각에 쓰는 종류·정렬·열 이름은 기존 허용 목록만 사용하고 입력 값은 그대로 매개변수 바인딩한다. dashboard_page의 optional_number·flag는 C.stats 안에 둔다. S.periods는 날짜·포함·중복의 공통 순수 함수만 담당한다. R.visits.list_periods는 상대 기간을 반환하고 S.visits.has_visit_period_conflict가 누락 날짜·편집 제외·교차 판단을 맡는다. country_delete_block도 조회와 귀속 결정을 같은 방식으로 나눈다.

### 3.3 R3·R5 · 호출표 읽기와 visits 내부 경계

3.2와 부록 A는 같은 경로를 사용한다. C·S·R은 각각 controllers·services·repositories다. 맨 왼쪽이 원래 함수 이름을 받는 소유자다. /는 선택 경로, 쉼표는 관련 호출 대상이며 모든 분기에서 호출한다는 뜻은 아니다. 실제 순서는 4절 기준이다. 부록 마지막 열은 **이동 전** 호출 이력으로만 읽는다.

- S.masters.save_country는 R.masters.lock_country_names와 R.masters.country_name_exists, S.masters.save_location은 R.masters.lock_country와 R.masters.location_name_exists를 사용한다. S.masters.validate_region_id → R.masters.lock_region은 FOR SHARE를 유지한다. S.masters.check_name은 사전 확인만 한다.
- S.reviews.list_candidates → S.reviews.load_reviews → R.stats.load_dashboard → review_018.prepare_reviews 순이다. S.reviews.decide는 R.locks.begin_018_write → R.reviews.find_target → R.locks.lock_018_destinations → S.reviews.load_reviews → S.reviews.save_review → R.reviews.delete_decision 또는 R.reviews.upsert_decision 순으로 호출한다. S.reviews.check_018_reviews는 verify_trip_reviews, verify_country_and_children, verify_new_reviews 중 하나를 거쳐 verify_reviews로 이어진다. 모두 S.reviews 소유다.
- S.trips.edit_trip과 S.visits 저장 함수가 검토를 호출할 때 같은 커서를 건넨다. S.reviews.check_018_reviews가 취소 사유를 돌려주면 **거래를 연 S가 해당 지점에서 rollback**하고 C.trips 또는 C.visits가 응답한다. 중첩 서비스의 종료와 바깥 종료를 중복하지 않는다. 별도 검토 요청의 거래는 S.reviews.decide가 소유한다.

**visits는 각 계층에 한 파일씩만 둔다.** 아래는 파일 안의 함수 묶음이다. 읽기·명령·검증별 새 패키지나 기능별 클래스는 추가하지 않는다.

|묶음|services/visits.py 내부 책임|협력 함수와 금지 경계|
|---|---|---|
|요청 조정·읽기·조립|read_detail, read_locations, group_trip_cities, timeline_order, load_details, load_trip_urls|R.visits.load_timeline, R.links.fetch_visit_urls·fetch_trip_urls가 행을 반환한다. GET은 쓰지 않는다. 이미 가진 커서를 쓰는 조립 함수는 연결을 열지 않는다.|
|국가·도시 저장|read_detail·read_locations가 연결·거래 범위를 관리하고 save_country_visit·save_city_visit는 넘겨받은 연결에서 저장과 성공 확정을 담당한다. visit_purpose_input과 has_visit_period_conflict는 규칙만 판단|R.visits.get_country_visit·get_city_visit·list_periods·child_periods, S.periods, R.locks 및 S.reviews 사용. 일반 오류 재표시는 같은 커서로 조회하고 1205/1213 뒤 읽기만 새 연결로 수행한다.|
|확인·충돌|confirm_city_change, confirm_score_removal, visit_conflict, country_delete_block이 사유와 자료 반환|R.visits.lock_country_visits·lock_child_visits로 귀속 확인. 확인·충돌 함수 또는 저장 함수가 해당 분기에서 취소하고 C.visits가 기존 HTML·JSON·문자열을 선택한다.|
|독립 명령|save_score, reorder, delete_visit, replace_trip_urls가 각각 거래 하나 소유|부모 잠금은 앞의 세 명령에서 R.trips.lock_visit_trip, 여행 링크에서 R.trips.lock_trip, 기간·평가·순서는 R.visits, 링크 저장은 R.links. 같은 이름의 S.visits.delete_visit은 업무 전체, R.visits.delete_visit은 DELETE와 행 수만 담당한다.|

<a id="visit-boundary"></a>

#### 6단계 독립 QA 보완 · 방문 저장의 실제 경계

5단계 승인 당시에는 두 save 함수가 각각 거래 전체를 소유하도록 적었다. 6단계 QA 대상 f13bec3eae583befc7f4c226c032fe13a02a5985에서는 §4.1의 최상위 서비스가 연결을 여는 원칙을 적용했다. 위 표와 §3.2·§4.3·부록 A는 실구현을 반영한 정정이다. 과거 설계 승인과 이번 차이에 대한 최종 승인은 구분한다.

기준본 app.py의 trip_detail(1899행)과 trip_locations(2142행)는 저장 전에 여행 행을 먼저 잠그고 같은 커서로 원본과 선택지를 읽었다. 입력 오류 때도 그 커서로 폼을 다시 만든다. 쓰기 함수에 진입한 뒤 별도 연결을 열면 이미 획득한 잠금과 조회 결과를 이어받을 수 없다. 기존 경계와 조회 순서를 유지하기 위해 상위 함수가 연결을 열고 아래 함수로 전달하는 구조를 택했다. 이는 구현상 선택이며 DB가 강제하는 유일한 구조는 아니다.

|단계|실제 책임과 예외|
|---|---|
|진입|[controllers/visits.py](../../../controllers/visits.py)의 trip_detail·trip_locations가 GET과 POST 모두 [services/visits.py](../../../services/visits.py)의 read_detail(411행)·read_locations(594행)를 호출한다. DB 연결을 얻은 상위 함수가 커서를 열며 저장 POST에서만 begin_018_write로 격리 수준을 설정한다. 국가 방문은 get_trip(lock=True), 도시는 lock_visit_trip 후 get_trip_country·list_parents를 사용한다.|
|저장|save_country_visit(318행)·save_city_visit(488행)는 받은 conn과 cursor로 검증·잠금·저장·중복 검토를 수행하고 성공 분기에서 commit한다. 도시 메모와 링크도 이 범위다. 저장 함수는 연결 생성·종료를 하지 않는다. 저장소는 커서로 SQL을 수행한다.|
|취소와 종료|확인·충돌 도우미, 검토 취소, 도시 입력 해석 오류 등에서 명시적으로 rollback한다. 일반 검증 오류나 조기 반환에 일괄 rollback을 추가하지 않는다. 국가 저장의 IntegrityError 처리는 내부에 있다. 바깥 read_detail은 저장 중 1205·1213에서 rollback하며 다른 OperationalError는 다시 던진다. read_locations는 MySQLError에서 rollback한 뒤 저장 중 1205·1213만 재조회한다. 둘 다 finally에서 연결을 닫는다.|
|재표시|잠금 오류는 닫은 뒤 reload를 돌려준다. 컨트롤러가 retry_notice=True로 한 번 다시 호출하면 새 연결에서 읽고 쓰기는 생략한다. 상세 요청은 422, 일반 입력 폼은 200이다. 일반 입력 오류는 새 연결 없이 재표시한다. 저장 함수 안에서만 오류를 판정하면 재조회 시 422가 사라진다. [6-5 오류 비교](06-logs/retry-order.log)를 참조한다.|

<a id="locks"></a>
## 4. 트랜잭션·잠금·예외 처리

트랜잭션은 한꺼번에 확정하거나 취소해야 하는 DB 작업 묶음이다. FOR UPDATE는 다른 요청이 같은 행을 먼저 바꾸지 못하게 하는 읽기다. **기존과 같은 시점에 같은 연결에서 같은 순서로 실행**하는 것이 분리의 합격 기준이다.

### 4.1 연결의 소유권

- 최상위 S의 요청 동작이 db.get_connection()을 호출한다. 한 요청이 기존에 별도 조회나 재표시를 위해 연결을 다시 열면 그 경계도 유지한다. R의 인자는 cursor가 첫 번째다. 같은 연결에서 DictCursor와 일반 커서를 바꾸는 곳은 열 이름 접근과 튜플 인덱스를 그대로 둔다. lastrowid·rowcount는 다음 SQL 전에 읽는다.
- 명시적 commit은 성공 분기에만 둔다. 기존 명시적 rollback과 finally의 close, with 종료에 따른 close를 구별한다. 예를 들어 검토 대상 변경 409는 현재 finally에서 닫히고, 검토 값 오류 422는 먼저 rollback한다. 중간 return을 무조건 commit하는 공통 장식자, 모듈별 별도 연결, 연결 풀, 자동 재시도는 도입하지 않는다.
- db._verify는 신원 확인 → 같은 세대 캐시 조회 → 필요 시 구조 검사 → rollback → 해당 세대 등록, 검사 후 읽기·쓰기 제한 복원을 유지한다. 검증 중 무효화 시 새 캐시에 이전 검사 결과를 쓰지 않는다. 잡아서 소비하는 DB 예외는 기존 위치와 동등한 곳에서 invalidate_on_error에 전달한다. 미처리 예외의 teardown과 DatabaseCompatibilityError의 기존 HTML/JSON 503 분기는 app에 남긴다. 검토 전용 차단이 DB 연결보다 먼저다.

### 4.2 경로별 실행 순서

RC는 begin_018_write가 지정하는 READ COMMITTED다. 대기 후 앞선 확정 결과를 새로 읽어야 하는 경로에 쓰인다. 아래에서 RC를 명시하지 않은 곳은 원래 격리 수준을 따른다. 전체 쓰기에 RC를 일괄 적용하지 않는다.

|경로·app.py 근거|보존할 순서와 실패 경계|
|---|---|
|국가 등록·수정 754, 794, 856|한글명이 있을 때 해당 분기의 GET_LOCK('TravelProject.country_add', 5) → 중복 검사 → 지역 지정 시 FOR SHARE → 저장. 수정에서는 기존 조회보다 먼저 잠그는 시점을 유지한다. 이름 잠금은 연결 단위다. commit만으로 풀리지 않으므로 모든 종료 경로의 close와 후속 획득을 검사한다. 1062의 기존 안내와 G-14 지도 코드 문구 유지.|
|도시 등록·수정 1190, 1312|선택한 국가 행 FOR UPDATE → 그 국가 내 이름 검사(lock=True, 편집 자신 제외) → 지역 잠금 → 저장. 소속 변경에 새 잠금을 덧붙이지 않는다. 같은 항목 동시 수정에 버전 필드를 도입하지 않는다. 빈 국가 두 곳의 동시 INSERT 교착 1213·500(Q3)과 기존 도시가 있는 정상 302 두 건을 별도로 본다.|
|여행 추가·수정·삭제 2511, 2574, 2674|추가는 기존 INSERT 경계. 수정 POST·삭제는 RC → 유효한 여행 행 잠금. 목적/날짜 변경 시 국가 먼저, 도시 다음, 각 종류에서 중복 제거·ID 오름차순. 목적 변경은 결정 삭제, 날짜만 변경은 미검토 재설정 → 여행 갱신 → 후보 확인 → 확정. 삭제는 관련 결정 무효화 후 같은 연결의 다른 커서로 is_deleted=1.|
|국가 방문 1912~2067|RC → 부모 여행 FOR UPDATE → 기존 행·입력·기간 검사 → 관련 국가 잠금 → 해당 분기에서 자식 도시 검사 및 대상 잠금 → 점수 확인/검토 무효화 또는 재검토 → 방문 변경 → 자식 포함 검토 → 확정. 1451·1452는 연결 도시 충돌 409, 1062는 기존 중복 안내.|
|도시 방문 2155~2412|RC → 여행 잠금 → 기존 상세와 부모 회차·기간·버전 검증 → 국가 잠금 → 기존·새 도시 ID 정렬 잠금 → 변경 확인 및 방문 저장 → 귀속·목적 → 검토 → 조건부 메모와 링크 차이 저장 → 확정. 방문·목적·메모·링크에 별도 commit 금지.|
|검토 저장 284~307|RC → life_visit_id의 대상 최초 조회 → 해당 목적지 잠금 → load_reviews 재조회 → 대상 일치 검사 → 결정 삭제 또는 저장. 최초 조회부터 없으면 422, 최초 조회 후 삭제되어 잠금 뒤 사라지면 409, 성공 303. 여행 잠금을 새로 앞세우지 않는다. 국가·도시별 after_lookup 409, after_commit 422, review_first는 검토 303 후 삭제 시 검토 행까지 제거되는지 확인한다.|
|방문 삭제 1731~1804|RC → 여행 잠금 → 대상 확인·잠금 → 현재 평점 비교 → 도시라면 상세 버전, 국가라면 같은 여행의 국가 행과 하위 도시 행 FOR UPDATE 후 귀속 판정 → 삭제 행 수 확인 → 확정. 1205/1213·1451은 각 409, 결과 불명 또는 rollback 자체 실패는 500을 보존한다.|
|순서 1514·점수 1626|순서는 부모 잠금 후 타임라인 재조회·그룹 버전·각 그룹 구성 비교 후 바뀐 순위만 갱신한다. 잘못된 본문 400과 오래된 버전 409를 구분한다. 점수는 여행 → 방문 행 잠금 후 목적 검사와 저장·취소를 수행한다. 두 경로 모두 잠금 오류 409지만 JSON 반환과 abort 차이를 합치지 않는다.|
|여행 링크 1857~1895|본문 키·중복·파일 유무 검사 → 연결 초기 rollback → 여행 잠금 → 링크 현재값과 버전 → 소유권 검증·차이 반영 → 확정. 자식 범위 잠금을 추가하지 않는다. 오래된 버전 409, 입력 오류 422, 019 테이블 부재 시 저장 503. 상세 조회의 1146은 기존 링크 비활성 표시를 유지한다.|
|대시보드 247~256|REPEATABLE READ → START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY → load_dashboard 전체 → 연결 종료 → 계산. 여러 조회가 같은 시점의 자료를 보게 한다. 검토 저장 중 R.stats를 빌릴 때는 이 읽기 전용 거래를 다시 시작하지 않는다.|

### 4.3 저장 중 확인이 필요한 경우

```mermaid
sequenceDiagram
  actor U as 사용자
  participant V as 여행 상세
  participant C as C.visits
  participant S as S.visits
  participant R as 잠금·방문·검토 저장소
  U->>V: 도시 변경 저장
  V->>C: POST와 현재 버전
  C->>S: read_locations
  S->>R: 같은 연결로 여행 잠금과 현재값 조회
  S->>S: save_city_visit에 동일 연결과 커서 전달
  S->>R: 기간 검사 후 국가와 도시 잠금
  alt 기존 정보 폐기 확인 필요
    S->>S: rollback 후 연결 종료
    S-->>C: 확인 토큰과 안내
    C-->>V: 409 confirm_change 또는 confirm_score
  else 방문 변경 가능
    S->>R: 방문 반영 후 검토 후보 확인
    alt 중복 판단 필요
      S->>S: rollback 후 연결 종료
      S-->>C: 후보 목록
      C-->>V: 409 review_candidates
    else 저장 확정 가능
      S->>R: 메모와 링크 저장
      S->>S: commit 후 연결 종료
      C-->>V: 기존 성공 응답
    end
  end
  opt 사용자가 확인
    V->>C: 새 요청에 선택값 포함
    C->>S: 처음부터 잠금 및 버전 재검증
  end
```

- 사용자 판단을 기다리는 동안 거래를 잡아 두지 않는다. digest의 입력 순서, confirmed_change·confirmed_score·review_choices, discard_draft·visit_version의 키 부재와 중복을 보존한다. 일반 제출의 confirm_score.html·confirm_review.html과 비동기 409 본문은 C가 분리한다.
- trip_detail은 OperationalError, trip_locations는 MySQLError를 각각 잡는다. 저장 중 1205/1213이면 기존 rollback·close 뒤 retry_notice=True로 **읽기만 한 번** 실행한다. S의 재조회 결과를 C가 기존 화면으로 돌려준다. 최초 POST를 재전송하지 않는다. 동일 코드가 나와도 경로별 예외 범위를 넓히지 않는다.
- 회차 연결 키 trip_country_id가 있으면 그 값으로만 찾는다. 값이 NULL이면 미배정이다. 키 자체가 없을 때만 단일 회차 또는 기간으로 추정하며 복수 후보는 미배정이다. group_trip_cities가 원본 행에 cities를 채우는 효과도 유지한다. 기간 한쪽이 비면 겹침을 단정하지 않고, 동일 기간과 경계일 당일 방문을 구분한다. calendar_view의 누락 키 보완도 그대로 둔다.

### 4.4 R4 · 기준 응답과 거래 종료 비교표

기준 app.py의 **분기별 명시 호출**을 기록했다. 각 행의 기대는 이동 전과 후에 동일하다. M은 commit, B는 rollback, X는 close이며 각각 1회다. X만 있으면 M=0, B=0, X=1이다. Ø는 연결을 얻기 전으로 세 호출 모두 0이다. 수동 rollback이 없는 연결 종료와 명시적 rollback을 구분한다. PyMySQL Connection.__exit__의 close도 X로 센다. 성공적으로 반환된 연결의 업무 구간만 기록하며 db._verify의 초기 rollback과 검사 실패 시 정리는 별도 열로 관측한다. 중간 SQL과 커서 종료 순서도 대조한다.

|경로·기준 위치|입력·분기|첫 HTTP 응답|업무 종료 순서|확인할 상태|
|---|---|---|---|---|
|공통 16~65|검토 전용 일반 요청 / 허용 경로의 금지 날짜·링크 JSON RecursionError(일반 파싱 오류는 후속 검증)|503 유지보수 / 422 JSON|Ø|훅 순서, 업무 미진입|
|공통 35~45, db.py|구조 가드 거부|503 HTML 또는 API·JSON·상세 헤더는 JSON|업무 Ø, 내부 검사 실패 정리 별도|캐시 오등록 없음. 접속 실패와 구별|
|home·travel, 이름 확인 762·1149|화면, 이름 확인 조기 반환 / 실제 확인 조회|200 HTML, duplicate=false / 200 JSON|Ø / X|쓰기 없음|
|목록 645·1008·2428|정상 조회|200 HTML|X|정렬·페이지·행 수|
|통계·달력 207~274, 319~373|필터 오류 / 정상 / 연결 후 DB 오류|400 / 200 / 503 HTML 및 부분 화면|Ø / X / X|Vary, 통계 no-store, 오류 표시|
|탐색기 376~642|잘못된 검색 입력 / 정상 조회 / 연결 후 DB 오류|400 / 200 / 503 JSON|Ø / X / X|항목·옵션·오류 필드|
|국가·도시 777~1391|GET·검증 거절·잠금 획득 실패 안내 / 수정 대상 없음|200 폼·부분 화면 / 404|X|기존 입력과 원본 행 보존|
|같은 경로|등록·수정 성공 / 잡힌 1062|일반 302·모달 303 / 200 재표시|M→X / B→X|신규 ID·Location, 중복 시 추가 0행|
|여행 추가 2511~2559|GET·폼 검증 실패 / 목적·날짜 파싱 오류 / 저장|200 / 422 JSON / 일반 302·모달 303|Ø / Ø / M→X|연결은 저장 가능할 때만 생성|
|여행 수정 2565~2665|GET·일반 검증 오류 / 대상 없음 / 목적·날짜 오류 또는 상세 검증 오류|200 / 404 / 422 JSON|X|여행·검토 행 불변|
|같은 경로|성공|상세 JSON 200, 모달 303, 일반 302|M→X|목적·날짜 변경에 따른 결정 행 포함|
|여행 삭제 2669~2695|대상 있음 / 이미 삭제 또는 없음|모달 삭제 204, 일반 302|둘 다 M→X|조건부 UPDATE의 실제 변경 1 또는 0행|
|검토 278~308|GET / 입력 오류·최초 조회 실패 / 잠금 후 대상 불일치 / 결정 저장|200 / 422 / 409 / 303|X / B→X / X / M→X|409는 명시적 B 없음. 삭제와 경합 시 상대 요청의 확정분 유지|
|국가·도시 방문 1899~2425|정상 조회 / 잘못된 action·대상 없음 / 일반 검증 실패|200 / 400·404 / 일반 200·상세 422|X|입력·후보·목록 보존|
|같은 경로|국가 목적 오류 1960, 도시 부모·목적 오류 2247 / 국가 하위 기간 거절 1996, 상세 파서 거절 2254|422 / 422|X / B→X|JSON과 일반 텍스트 차이 유지|
|같은 경로|성공 / 국가 저장의 1062 / 1451·1452|상세 200·일반 302 / 일반 200·상세 422 / 409|M→X / B→X / B→X|목적·평가·검토·메모·링크가 함께 반영되거나 모두 보존|
|공유 확인 1664~1712, 1833~1853|버전 충돌·도시 교체·점수 제거·검토 후보 / 검토 입력 오류|409 / 422|B→X|확인용 필드·템플릿 유지. 새 확인 요청은 별도 거래|
|방문 저장 2107~2117, 2402~2412|1205·1213, 재조회 정상|일반 200 재표시·상세 422|B→X 후 새 연결 X|두 번째 연결은 저장 0회, 세 번째 연결 없음|
|순서 1504~1544|본문 오류 / 부모 없음·그룹 변조·버전 충돌 / 정상·변경 없음 / 잠금 오류|400 / 404·400·409 / 200 / 409 JSON|Ø / X / M→X / B→X|변경 없음도 확정, 그룹 간 이동 금지|
|평점 1612~1661|종류·필드 오류 / 잠금 후 대상 없음·변경·희망 / 저장·취소 / 잠금 오류|404·400 / 404·409·422 / 상세 200·일반 303 / abort 409|Ø / X / M→X / B→X|평가 행·취소·응답 형식|
|방문 삭제 1716~1804|사전 거절 / 부모 없음·자식 차단·평가 불일치·삭제 0행 / 성공|400 / 404·409 / 200 JSON|Ø / B→X / M→X|rowcount=1, 다른 회차와 링크 보존|
|같은 경로|연결 후 1205·1213·1451 / 기타 DB 오류 / rollback도 실패|409 / 500 / 500|B→X / B→X / B 시도 실패→X|결과 불명 문구와 로그, 별도 연결에서 최종 상태 확인|
|여행 링크 1857~1895|형식 오류 / 대상 없음·버전 충돌·파싱 오류 / 정상|422 / 404·409·422 / 200|Ø / B→B→X / B→M→X|첫 B는 업무 시작 시 기존 스냅샷 폐기|
|같은 경로|초기 B 이후 1205·1213 / 1146|409 / 503|B→B→X|상세 GET의 1146은 200·X 및 링크 비활성|
|기타 예외|통계·달력·탐색기 연결 자체 실패 / 국가·도시에서 처리되지 않은 1213 등|503 / 운영 오류 처리 500|Ø / 연결 후 X|테스트 예외 전파 설정과 실제 HTTP 관찰 구분. Q3 재현 유지|

**오류 주입 세부 기준** — test_visit_delete.test_failed_commit_rolls_back에 해당하는 commit 예외는 성공 M=0과 시도 1을 구분하고, 주입한 오류 코드의 응답·B→X와 원본 행을 본다. 연결 실패로 conn을 받지 못한 delete_trip_visit은 업무 Ø다. db.get_connection 내부에서 검증에 실패하면 db.py:144~162의 별도 rollback 시도와 열린 연결의 close를 기록한다. trip_detail의 처리 대상 외 OperationalError는 다시 던지고 X, trip_locations의 MySQLError는 B 후 재전파 또는 재조회한다. 정상 절차와 예외 절차의 호출 수를 합산하지 않는다.

**비교 절차** — 6-0에서 같은 입력과 seed로 각 행의 선택지를 별도 사례로 나눈다. 요청 ID, endpoint, query·헤더, 첫 응답 코드·본문·Location·Vary, 연결별 SQL·M/B/X 순서와 성공/실패, 새 연결로 읽은 관련 행을 원본과 이동본에서 대조한다. 리다이렉트를 자동으로 따라가지 않는다. 실패한 commit을 성공 M으로 기록하지 않는다. 예외 주입은 연결 전·쓰기 직후·확정 시도·취소 중을 구분한다. 명시적 rollback 실패나 연결 단절은 저장 여부를 추정하지 않는다. 응답이 같아도 종료 순서, 횟수, 최종 행 중 하나라도 다르면 불합격이다. 기준 실행이 정적 표와 다르면 해당 이행을 멈추고 재현 자료를 근거로 표부터 검토한다.

<a id="front"></a>
## 5. JavaScript·CSS 및 템플릿 분리

### 5.1 JS 파일·상태 소유자

현재의 일반 스크립트 방식을 유지한다. 새 파일은 즉시 실행 함수로 내부 변수를 감싸고 페이지 전용 초기화 함수만 노출한다. 예를 들어 window.TripDetailParts에 order·rating·notes 세 초기화 함수만 두고 각 파일의 최상위에서는 이벤트를 연결하지 않는다. 진입점은 필요한 DOM과 콜백을 한 번 전달한다. import 번들러나 전역 이벤트 버스는 필요 없다.

|현행 구간|목표와 넘길 값|검증 포인트|
|---|---|---|
|trip-detail.js 1~29, 169~202, 412~610|기존 진입점에 카드 토글, show·visitActions·edit, 재표시, 여행 링크 패널, submitVisit와 dialog 제출 유지. page·dialog·options와 경로별 savedKey 소유|저장 중 취소 방지, 활성 컨트롤만 잠금·복원, 확인 후 재전송, 취소 시 제출 0회. 링크 폼 전용 제출과 상위 dialog 중복 방지|
|30~104|trip-order.js에 readGroups·refreshMoves·setEditing·버튼·정렬 저장. 진입점과 같은 상태 객체의 saving 및 savedKey를 전달|그룹 경계 이동 제한, 초기 순서 복구, 변경 없을 때 비활성, 버전 충돌, 저장 메시지|
|105~168|trip-rating.js에 notifyRating, 타이머, 각 .td-rating 제출 처리. 기존 폼별 상태 유지|등록·취소 후 표시와 오류 메시지 시간, 점수 단독 요청이 방문 제출로 번지지 않음|
|203~411|trip-notes.js에 platformLabel·visitNotes·renderNotes·setupNotes와 내부 날짜·추가·요약·직렬화 함수. 필요한 DOM 참조 전달, setupNotes가 돌려주는 직렬화 함수 유지|도시 메모와 여행 링크 공유, 날짜 없는 링크, 순서·삭제, 잘못된 입력 펼치기, 빈 배열과 필드 생략 구분|
|travel.js 48~79, 149~308|travel-render.js로 표시·레코드 키·요약·지역·태그·빈 상태·상세·목록 렌더 이동. DOM·상태 참조와 선택·검색 콜백을 받는다.|선택 강조·닫힌 상세·빈 결과·텍스트 안전 출력. 렌더 시 새 검색을 자동 발생시키지 않는다.|
|travel.js 나머지|기존 진입점이 createTravelFilters, 정렬, buildParams, fetchTravelRecords, loadResults, initialize, 이벤트·요청 번호를 소유|선택값·닫힘 상태·디바운스·requestId로 늦은 응답 무시. 전체 목록과 화면 필터 결과의 구분 유지|

- [trips/detail.html](../../../templates/trips/detail.html)에서 기존 city-period.js 다음에 세 부분 스크립트와 trip-detail.js를 의존 순으로 배치한다. 새 파일과 진입점은 defer로 순서 보장, async 금지. 별도 trips/locations.html의 city-period.js 사용은 유지한다.
- [travel.html](../../../templates/travel.html)은 base.html을 거치지 않는다. 기존 travel-filters.js → travel-render.js → travel.js 순서를 유지한다. calendar.html과 dashboard.html도 쓰는 travel-filters.js, _record_dialog.html의 record-dialog.js, 관리자 name-check.js와 통계 지도·ECharts 자산은 이동하지 않는다. 부분 응답 교체 때 문서 전체 초기화를 반복하지 않는다.
- 기존 DOM id, class, data-*, 폼 name, URL 생성, sessionStorage 키, focus 및 닫기 순서는 화면과 서버의 계약이다. 표시 텍스트·HTML 구조와 요청 필드는 바꾸지 않는다. 분리한 각 파일은 원본에서 읽던 바깥 변수 목록을 먼저 대조하고 누락된 참조가 있으면 해당 묶음 이동을 중단한다.

### 5.2 CSS 적용 순서

[base.html](../../../templates/base.html)은 travel.css → archive.css → extra_styles, travel.html은 travel.css → travel-filters.css 순이다. 같은 선택자라도 뒤에 로드된 규칙이 이길 수 있으므로 초기에 화면별로 무리하게 중복 제거하지 않는다.

1. 원본 1~134행(변수·기본 요소·헤더)을 travel-base.css, 135~815행(탐색기 본문과 공통 footer 포함)은 travel.css, 816~979행은 travel-responsive.css로 연속 구간 분리한다. footer를 뒤에서 앞으로 옮기지 않는다. 양 템플릿의 기존 travel.css 한 자리를 이 순서의 세 link로 대체한다. 기존 archive.css·extra_styles·travel-filters.css보다 모두 앞이다.
2. 미디어 쿼리의 기존 순서 980 → 1100 → 900 → 680px와 내부 선택자 순서를 보존한다. 파일명만 보고 탐색기 규칙을 다른 페이지에서 제외하지 않는다. .status, .empty-state, .detail-close, footer, .admin-nav는 다른 화면의 계산된 스타일과 함께 확인한다.
3. CSS 규칙의 순서·속성·상대 URL과 폰트 적용 전후를 대조한다. 320·375·390·1280·1440px 및 각 경계 전후 1px에서 헤더, 검색, 상세, 달력, 목록, 모달의 줄바꿈·넘침·버튼 간격을 비교한다. 새 CSS 요청 실패, 콘솔 오류, 중복 이벤트나 시각 차이가 있으면 해당 분리 단위만 원복한다.

### 5.3 R6 · 자동 비교와 복구

아래는 7단계에서 구현할 비교 절차다. 현행 [test_dashboard_browser.py 61·155행](../../../tests/test_dashboard_browser.py)의 1440×1000·390×844 캡처는 환경 변수에 따른 선택 저장이다. 기존 Edge 완료 신호나 이 파일만으로 전체 화면이 자동 비교됐다고 판정하지 않는다.

1. **기준 고정** — 6단계 시작 전 4단계 승인본, 7단계 시작 전 6단계 승인본을 각각 별도 작업 사본으로 준비한다. 6단계에서도 화면 차이가 없음을 먼저 확인한다. 동일한 격리 seed·앱 설정·Windows 글꼴·Edge 빌드·Playwright·한국어·Asia/Seoul·기준일·배율 100%·DPR 1·색상 모드로 실행한다. 가변 포트 등은 별도로 기록한다. 데이터 쓰기는 시나리오마다 초기화한다. 최초 기준에서 같은 상태를 두 번 찍어 자체 차이가 있으면 환경부터 정리한다.
2. **수집** — 기존 Edge 네 시나리오의 실제 크기와 단언을 유지한다. 추가 비교는 높이 900px 고정, 너비 320·375·390·1280·1440 및 680·900·980·1100 각각 -1/0/+1px로 한다. 기존 대시보드 두 해상도도 별도 유지한다. Playwright로 응답과 화면 갱신 완료, aria-busy 해제, 폰트·이미지·차트 렌더 완료를 기다린다. 임의 sleep을 완료 신호로 쓰지 않는다. 애니메이션과 캐럿은 양쪽 캡처에서 동일하게 정지한다.
3. **자동 대조** — 동일 동작 순서로 전체 페이지와 핵심 요소 PNG, DOM·스타일 JSON, 콘솔·pageerror·요청 내역을 저장한다. 변경 전후 JS의 검색·정렬·필터·저장·닫기 결과, 포커스와 ARIA, 요청 횟수·메서드·경로·본문·응답을 자동 비교한다. 신규 정적 자산의 승인된 경로·로드 순서만 예외로 두고 404·중복 초기화·추가 POST는 실패다. CSS는 원래 구간과 분할 파일을 실제 로드 순서로 읽어 CSSOM의 미디어 조건·선택자·속성·값·중요도 순서를 대조한다.
4. **산출물과 합격선** — 향후 증빙은 단계/기준 SHA/화면/상태/크기별로 before·after·diff PNG와 style·network·환경 요약을 나누고 변경본 SHA와 입력 해시를 남긴다. 동일한 크기로 디코딩한 픽셀과 getComputedStyle 값, getBoundingClientRect·scrollWidth·clientWidth를 비교한다. 원칙은 승인되지 않은 차이 0이다. 불안정한 시각·날짜는 먼저 고정하고 전체 화면 마스킹이나 일괄 허용 오차로 통과시키지 않는다. 비교 누락·선택자 미발견·기준 덮어쓰기도 실패다.

|화면과 재현 상태|중점 관측 대상|
|---|---|
|탐색기 첫 화면·필터·빈 결과·정렬·선택·상세 닫기|.site-header, .record-row, #detail-card, .empty-state의 표시·순서·색상·간격과 가로 넘침|
|여행 상세 열기·순서 편집·평점·메모/링크·409 확인 후 취소|#td-order, .td-rating, #record-dialog, #td-content의 disabled·열림·버튼 위치·초점·저장 요청 수|
|달력 필터 펼침·초기화·월과 날짜 이동|#panel, #toggle, #calendar-results, #day-detail의 겹침·선택 유지·텍스트와 요청 취소|
|공용 스타일 소비 화면|국가·도시·여행 목록과 폼, 통계·검토 화면의 실제 존재하는 헤더·footer·상태 표시·모달. display, position, width, height, flex/grid, margin, padding, font, line-height, color, overflow 및 관련 가상 요소 확인|

7-1·7-2·7-3마다 비교 실행기는 기준본과 변경본에 동일한 시나리오 명단을 적용한다. 화면별 필수 선택자와 허용한 정적 파일 차이는 실행 전에 고정한다. 누락·중복·미완료·예상 밖 차이가 있으면 비정상 종료하고, 비교 기록에는 시나리오 ID, 두 SHA, 실제 브라우저 실행 파일과 버전, 화면 크기, 최초 차이 좌표, 속성명과 양쪽 값을 남긴다. 예를 들어 정렬 버튼의 1px 이동은 픽셀과 위치 비교 모두에서 검출해야 한다. test_dashboard_browser.py의 Chromium 선택 분기는 그대로 두되 승인용 Edge 비교에서는 실제 Edge 사용을 별도로 확인한다.

**복구** — 7-1·7-2·7-3마다 실패 화면, 뷰포트, 최초 오류, 요청·스타일 차이를 보존한다. 먼저 새 파일 누락·실행 순서·이벤트 이중 등록·CSS 우선순위를 조사한다. 해결 전에는 해당 묶음의 JS/CSS와 참조 템플릿을 직전 합격본으로 함께 복구하고 새 브라우저 컨텍스트로 실패 사례와 공통 소비 화면을 재비교한다. 원인 해소 뒤 해당 묶음 전체와 단계 종료 회귀를 다시 통과해야 한다. 비교 스크립트의 실패 검출력도 임시 복사본에서 클릭 핸들러 중복·CSS 순서 교환에 따른 실제 스타일 변화·고의 1px 이동으로 확인한다. 기준 이미지는 새 결과로 자동 교체하지 않는다.

<a id="trace"></a>
## 6. 화면에서 소스와 DB까지 찾는 법

예를 들어 “도시 메모를 저장했는데 사라졌다”면 브라우저 개발자 도구의 네트워크 탭에서 해당 POST를 고른다. 요청에 선택한 여행·국가·방문 ID와 메모 필드가 있었는지, 응답이 확인 요청인지 실제 성공인지부터 확인한다. 다음 표에서 왼쪽부터 따라가면 된다. 경로의 숫자는 여행 ID와 국가 ID가 다른 값이다. 국가 ID와 국가 방문 회차 ID도 구분한다.

|증상 또는 화면|템플릿 · JS → 요청|현행 진입점 → 목표 파일|DB에서 읽거나 바꾸는 대상 · 첫 확인|
|---|---|---|---|
|국가 목록의 횟수가 달라짐|countries/list.html → GET /countries|countries → controllers/masters.py → services/masters.py → repositories/masters.py|country_region_view, country_visit_count_view, country_score_view. 실제 방문 수와 표시 수를 구별하고 원본 열을 직접 합산하지 않는다.|
|국가·도시 등록 중복 안내|countries 또는 locations의 _form.html · name-check.js → check-name 후 add/edit POST|check_country_name, check_location_name → masters 계열|country_list, location_list, region_list. 사전 확인과 최종 잠금 후 검사 결과를 분리한다.|
|여행 수정 후 목적·공개 변경|trips/_form.html → /trips/7/edit|edit_trip → trips 계열 → services/reviews.py|trip_list.trip_type·calendar_visible_yn, trip_country_review·trip_location_review. 목적 변경과 날짜만 변경했을 때 결정 행 차이 확인.|
|국가 방문이 예상과 다름|trips/detail.html · trip-detail.js → /trips/7|trip_detail → visits 계열|trip_country_list.trip_country_id·visit_purpose, trip_country_purpose_view. 기본 여행 목적과 명시적인 재정의 구분.|
|도시 메모·외부 링크가 사라짐|trips/detail.html 또는 trips/locations.html → /trips/7/countries/3/locations|trip_locations → services/visits.py → repositories/visits.py·links.py|trip_location_list.memo·trip_country_id, trip_location_url. visit_version과 409 확인 응답 뒤 실제 재요청 여부, 같은 거래의 저장 행 확인.|
|여행 자체 링크 저장 실패|.td-trip-links → /trips/7/urls|update_trip_urls → services/visits.py → repositories/links.py|trip_url과 trip_urls_version. 도시 링크와 별개다. 503이면 019 테이블 준비 여부를 확인한다.|
|순서·점수·삭제 충돌|#td-order 또는 .td-rating, 삭제 버튼 → city-order, visits/.../score, visits/delete|save_city_order, score_visit, delete_trip_visit → visits 계열|trip_location_list.sort_order, trip_country_score·trip_location_score, 부모 방문과 자식 귀속. 오래된 버전과 잠금 오류를 응답 문구로 구분한다.|
|탐색기 목록·상세|travel.html · travel.js → /api/travel/options, /api/travel/search|travel_options, travel_search → explore 계열|두 종류 visit_count_view·score_view, region_list와 방문 조건. 응답은 정상인데 화면이 다르면 최신 requestId와 정렬 상태를 확인한다.|
|달력 날짜·필터|calendar.html · calendar-filters.js → /calendar|calendar_page → services/explore.py → calendar_view.build_month|trip_list.is_deleted·calendar_visible_yn, 두 방문 목적 VIEW. X-Calendar-Results와 Vary, 선택 월·일·필터 유지 확인.|
|통계 숫자·지도|dashboard.html · dashboard.js → /dashboard|dashboard_page → services/stats.py → repositories/stats.py → dashboard_018.build_dashboard|방문·평점·검토·지도 코드. X-Dashboard-Results와 Vary, 전체 최초 방문과 필터 내 집계의 차이 확인.|
|중복 검토가 저장되지 않음|dashboard_reviews.html → /dashboard/reviews|review_visits_018 → services/reviews.py → repositories/reviews.py|trip_country_review 또는 trip_location_review의 life_visit_id·ordinary_visit_id·state. 대상 변경 409와 입력 오류 422 구분.|

위 DB 확인은 구현 단계의 격리 데이터 기준이다. HTTP 200인 폼 재표시나 303 이후 GET을 저장 성공으로 단정하지 않는다. 원래 응답의 본문·Location과 별도 연결의 최종 행을 함께 본다.

### 6.1 R5 · 사용자 가이드 반영 계획

이번 단계에서는 이 설계서만 수정한다. 6단계의 각 서버 이행 묶음이 검증되면 [02-files](../02-files.md)에 실제 경로와 호출 방향, [03-features](../03-features.md)에 화면별 요청·판정·저장 흐름, [04-data](../04-data.md)에 테이블·VIEW·거래 경계를 반영한다. 7단계에서는 JS 진입점·이벤트·선택자·CSS 로드 순서와 [05-edit](../05-edit.md)의 수정 예시를 갱신한다. 단계별 승인본 SHA와 함께 완료된 항목만 현행으로 표시하고 [라우트 명세](../13-routes.md)와 연결한다.

각 안내 행은 **화면 조작 → 템플릿·선택자 → 이벤트와 요청 → C 함수 → S의 판단·거래 → R과 SQL 대상 → 응답과 화면 갱신 → 관련 테스트** 순서다. 예를 들어 도시 메모는 trips/detail.html → trip-detail.js의 submitVisit → trip_locations → S.visits.read_locations → S.visits.save_city_visit → R.visits.update_memo와 R.links.save_urls → trip_location_list.memo와 trip_location_url → 409 확인·취소 또는 200 저장 순으로 추적한다. 7단계에 setupNotes가 trip-notes.js로 이동한 뒤에도 제출 소유자는 trip-detail.js다. 점검자는 링크와 함수 존재, 요청 헤더·최종 행·원본 테스트 ID를 따라가고 잘못된 옛 경로가 남으면 해당 안내를 완료 처리하지 않는다.

<a id="steps"></a>
## 7. 6·7단계 구현 순서

**공통 중간 기준** — 작업 묶음마다 이동 전후 diff를 비교한다. 함수 이동과 로직 개선을 섞지 않는다. 기존 Flask url_map의 endpoint, 인자, methods, 뷰 함수, 자동 HEAD·OPTIONS와 실제 url_for 생성 결과를 대조한다. run_regression.py는 unittest 명단과 모드 검증을 수행한다. 모듈 이름으로 임의 실행하면 격리 준비가 빠질 수 있으므로 아래 이름은 확인할 테스트 범위이며 실행은 8절의 그룹을 사용한다.

|순서|이동 단위|진행 조건|
|---|---|---|
|6-0|승인된 기준 SHA의 격리 사본과 작업 사본, 응답·SQL·테스트 ID·정적 파일 목록 확보|같은 seed로 기준 회귀를 먼저 통과. 전체 HTML·부분 HTML·JSON·상태·Location·Vary·최종 행 비교 자료 확보|
|6-1|app 등록과 C.inputs, home·travel, 기간 순수 함수. 라우트는 이동한 것만 새 등록으로 교체|일반/검토 전용 훅 순서, 정적 파일, 오류 처리, Jinja url_for, test_018_access_guard·test_trip_countries·test_trips|
|6-2|탐색·달력 조회 → 통계 조회 → 검토의 통계 조회 의존성 변경. 2.3절에 따라 검토 endpoint는 6-4까지 유지|test_travel, test_calendar, test_dashboard*, test_world_map, test_018_independent_review. E1~E5 독립 기대값·부분 응답 비교|
|6-3|국가 읽기와 저장 → 도시 읽기와 저장. 사전 검사와 잠금 SQL을 구분|test_countries, test_locations, test_region_validation, test_visit_mysql의 G-01~07·13·14. 이름 잠금 해제·기존 unlimited 값 보존|
|6-4|R.locks와 검토 GET·POST 및 결정·후보 확인 → 여행 추가·수정·삭제. 미이동 방문 함수도 새 커서 기반 검토 함수를 사용|test_trips, test_018_expand_mysql, test_018_independent_review, G-09·10. 잘못된 검토 입력과 확인 취소 후 전체 롤백|
|6-5|R.links 및 타임라인 조회 → 여행 링크·평점·순서 저장 → 국가 방문 → 도시 방문 → 방문 삭제. 각 저장 경로 단위로 S와 R을 함께 이동|test_trip_urls, test_trip_countries, test_visit_delete, test_visit_mysql, test_rating_browser. 부모 선점, 버전·점수 확인, 오류 주입, G-09~13 및 Q3 재현 분기 확인|
|6-6|잔여 SQL·하위 모듈의 app 역참조·중복 등록·옛 패치 대상을 제거|3개 실행군과 브라우저·실행기·결함 주입·해시 검증. 승인 후에만 7단계 진행|
|7-1|6단계 승인본 화면을 캡처하고 정렬·평점·메모 순으로 trip-detail.js 분리|각 이동 후 방문 등록·수정·삭제·확인 취소·중복 클릭·URL·모바일 재확인|
|7-2|travel-render.js 분리, 선택·검색 순서 비교|응답 역전, 빈 결과, 필터 초기화, 상세 닫기, 달력 이동, 통계 공유 필터 확인|
|7-3|travel.css 연속 구간 분리와 두 진입 템플릿의 로드 순서 수정|계산된 스타일·스크린샷·네트워크 대조와 전체 종료 검증. 기능·문구·시각 변경은 별도 승인|

**동일성 판정 방법** — 격리된 동일 초기 자료에서 기준본과 변경본을 따로 실행한다. 요청별 원래 상태 코드, 리다이렉트 전 응답, JSON 키와 값·배열 순서·NULL, HTML 텍스트·속성·선택값, 각 URL의 반환값을 남긴다. SQL은 문장 순서, 바인딩 값·타입, 잠금 범위, 커서 종류, 거래 종료와 DB 최종 행을 대조한다. 시간·포트처럼 실행마다 달라지는 값은 비교에서 제외한 사유를 기록한다. 버전 토큰과 오류 메시지는 임의로 제외하지 않는다. 7단계에서 예정한 script/link 참조 변경 외의 DOM 차이는 조사한다. 개인 DB와 운영 접속 값은 사용하지 않는다.

<a id="tests"></a>
## 8. 기존 304개 검증 보존과 복구

### 8.1 명단과 실행군

[regression_ids.json](../../../tests/regression_ids.json)과 [coverage_contract.py](../../../tests/coverage_contract.py)의 기준 목록을 고정한다. 현행 234+19=253, 전환 21+18=39, 구형 5+7=12로 **304회**다. 고정 하위 조건 171개와 별도 자동 생성 조합 16개는 304회에 가산하지 않는다. 모듈과 클래스·메서드 ID는 그대로 유지한다. 아래 표는 기준 JSON에서 모듈별로 집계했다.

|tests/ 모듈|현행|전환|구형|
|---|---:|---:|---:|
|test_018_access_guard.py|0|17|0|
|test_018_expand_mysql.py|6|8|0|
|test_018_independent_review.py|8|1|0|
|test_calendar.py|11|0|0|
|test_countries.py|22|0|4|
|test_dashboard.py|27|0|2|
|test_dashboard_018.py|8|0|0|
|test_dashboard_018_http.py|2|0|1|
|test_dashboard_browser.py|1|0|1|
|test_locations.py|16|0|1|
|test_purpose_018.py|7|0|0|
|test_rating_browser.py|6|0|0|
|test_region_validation.py|4|0|0|
|test_travel.py|10|0|0|
|test_trip_countries.py|23|0|0|
|test_trip_urls.py|14|3|0|
|test_trips.py|14|0|0|
|test_visit_count_views.py|0|4|0|
|test_visit_delete.py|12|0|0|
|test_visit_mysql.py|58|6|3|
|test_world_map.py|4|0|0|
|합계|253|39|12|

- [run_regression.py](../../../tests/run_regression.py)의 run_methods가 unittest로 실제 파일을 수집한다. 현행과 전환은 같은 작업 트리의 292개를 검색하고 각 명단만 선택한다. 구형은 c41b8a09d2574fc1622bb286c2f3e5fe1cc7e499 아카이브와 그 안의 테스트를 사용한다. tests/legacy_guard.py의 독립 프로세스·원본 파일 검증과 현재 db.py의 가드를 섞지 않는다. 없는 객체·잘못된 로딩·명단 오류는 실패다.
- RequiredResult.verify의 필수 하위 시나리오와 실제 로그를 비교한다. test_trip_urls.ExpandedURLs의 test_all_types_and_review_mode와 test_review_only_links 각각 두 VIEW × 네 목적을 확인한다. 고의 누락·등록 축소·중복·오류·Skip이 전체 실패로 전파되어야 한다. 304회 통과만으로 하위 조건을 대신하지 않는다.
- 기존 테스트를 지우거나 새로운 테스트로 바꿔 수량을 맞추지 않는다. 분리가 필요하면 원본 ID 아래 subTest를 먼저 검토하고, 별도 ID가 필요하면 사유·부모 ID·자식 ID·명단 변화를 승인받아 기록한다. 원본 목적은 모든 하위 조건이 통과할 때 충족한다.

### 8.2 테스트가 참조하는 경계

**가장 먼저 해소할 위험은 모의 연결의 우회다.** tests/*.py에서 직접 patch 문자열로 app.get_connection을 가리키는 곳만 107회다. 이는 중복·주입 문자열이 있는 정적 참조 수이며 테스트 수와 다르다. 옛 위치의 함수를 모의 처리해 놓고 새 위치가 실제 연결을 여는 상황을 막는다.

|현행 의존 지점|옮길 위치와 보존 증명|
|---|---|
|app.get_connection, patch.object(app, "get_connection"), test_visit_mysql.VisitMySQLTest.route_connection|S에서 import db 후 db.get_connection()으로 호출한다. 새 호출부의 db.get_connection을 패치하고 전환 중에는 8.2.1절처럼 요청별로 한 경로만 허용하고 반대쪽은 차단한다. db 자체를 검사하는 test_018_access_guard에는 실연결을 유지하고 검토 전용 차단 조건에서만 미호출을 확인한다. private_mysql의 루프백·포트 제한은 최하단에 유지한다.|
|test_trip_countries와 test_018_expand_mysql의 from app import 및 app.has_visit_period_conflict|group_trip_cities·timeline_order·has_visit_period_conflict는 services.visits, visit_period_conflicts는 services.periods, load_timeline은 repositories.visits에서 조회한다. 잠금 사이에 대기시키던 호출 위치와 SQL 순서를 대조한다.|
|app.lock_018_destinations, app.lock_country_names, app.location_name_exists|각각 repositories.locks와 repositories.masters의 실제 조회 지점을 패치한다. 모듈 속성으로 조회하고 복사한 함수 별칭에 패치가 무시되지 않는지 호출 횟수로 확인한다. coverage_races.py 및 check_coverage_faults.py의 주입 문자열도 포함한다.|
|test_trip_urls의 app.load_trip_urls, app.json|조회 후 대기는 버전 산출을 포함하는 services.visits의 링크 읽기 함수에 유지한다. 특수 날짜 JSON 파서의 RecursionError는 훅이 남는 app.json에 한정하고 Flask와 trip_urls의 JSON에는 개입하지 않는다.|
|dashboard_018.load_dashboard, review_018.load_reviews, visit_details 및 trip_urls의 SQL 함수|coverage_metrics, test_dashboard*, test_018_independent_review, test_visit_mysql 등 호출자와 로컬 import를 실제 호출 경로에 맞춘다. prepare_reviews와 전환 도구의 load_dashboard 경로는 2.1절 예외를 적용한다. 링크 SQL은 R.links, 조회 결과에 버전을 부여하는 함수는 S.visits로 구분한다. 계산 기대값·실제 SQL VIEW와 비교 방향은 바꾸지 않는다.|
|app.app, app.__file__, VISIT_LOCK_RETRY_MESSAGE|루트 app.py와 Flask 객체·진입 경로 유지. 메시지는 C.inputs 한 곳에서 관리하고 C와 test_visit_mysql 소비처를 같이 옮긴다. app.py의 필터 등록은 C.inputs.format_average_score를 같은 이름으로 등록한다.|
|문자열 결함 주입과 임시 모듈 로딩|check_qa_mutations.py의 M06·07은 R.masters, M08은 S.reviews, M09·11은 S.visits, M10·12는 R.locks에서 해당 문맥을 찾는다. check_legacy_faults.py의 날짜·검토 훅, app.get_connection 대체, check_phase4_mutations.py의 하위 프로세스와 파일 로딩도 대조한다.|

**직접 모의 호출을 확인할 곳** — tests/coverage_races.py의 test_review_delete_race는 review_018.save_review와 load_reviews를 감싼다. 두 대상을 services.reviews로 옮겨 최초 조회 후 대기 조건에서는 load 1회, 삭제 후 최초 조회 조건에서는 load 0회, 검토 선점 조건에서만 save 1회를 확인한다. tests/check_legacy_faults.py의 guards.app.get_connection 교체도 실제 서비스가 참조하는 db 모듈에 적용한다. 새 모듈의 예외 클래스가 Flask 핸들러에 연결됐는지 확인해 엉뚱한 500을 의도한 실패로 오인하지 않는다.

R.stats의 기존 이름을 직접 가져간 테스트와 새 서비스의 모듈 속성은 바인딩 시점이 다르다. 모의 대상을 바꾸기 전에 주입한 예외나 고유한 응답이 실제 요청 결과에 반영되는지도 확인한다.

패키지 이동 후 임시 파일 하나만 복사하면 원본 패키지가 먼저 로드될 수 있다. 향후 변형 검증은 임시 작업 사본에 필요한 패키지와 __init__.py를 포함하고 새 프로세스에서 전체 모듈 이름과 __file__의 실제 경로를 확인한다. 변형 전 원문과 대체 횟수를 기록한다. 코드가 없어져 변형되지 않음, import 오류, 기본 설정 실패는 결함 검출로 인정하지 않는다. FakeCursor의 SQL 순서·fetch 결과·rowcount·lastrowid·예외 지점과 실제 MySQL의 롤백·잠금 관측을 함께 유지한다.

### 8.2.1 R2 · 모의 패치 전환과 연결 차단

> 6단계 조건부 승인 보완 · 아래 1항의 6-0 당시 요청별 전수 기록은 확보되지 않았다. 이후 기준 SHA와 f13bec3 임시 사본에서 각각 1,432개 요청을 계측했다. 두 고정본의 연결 횟수와 관측 이벤트 순서가 일치했다. 중간 이행본별 소급 검증은 포함하지 않았다. [실행 범위·한계](06-backend.md#qa6) · [요청별 횟수와 원래 순번](06-logs/connections-pairs.csv)

패치는 테스트 중 특정 이름이 가리키는 함수만 바꾸는 수단이다. 다음은 기준 코드와 목표 경로의 대응이다. **107은 15개 모듈의 직접 문자열 patch 지점 수**다. 실행 횟수와 다르며 patch.object, 조합 문자열, 변형 소스 안의 문자열은 별도다. 아래 모듈명은 tests/test_ 접두사와 .py를 생략했다.

|세트·직접 지점 수|현재 대체 방식과 근거|이동 시점 → 새 대상 / 확인|
|---|---|---|
|calendar 4, travel 10, dashboard 5, dashboard_018_http 3, dashboard_browser 1|app.get_connection에 모의 연결 또는 예외|6-2 → db.get_connection. 실제 통계 조회를 가짜로 바꾸는 dashboard 3곳·dashboard_browser 2곳 및 dashboard_018_http:33의 module + '.load_dashboard'도 repositories.stats.load_dashboard로 변경. 브라우저의 app.view_functions 두 키는 유지|
|countries 22, locations 16, region_validation 1|FakeConnection·커서·순차 응답|6-3 → db.get_connection. 재표시와 후속 요청을 구분해 side_effect 목록 소비 순서 확인|
|018_independent_review 1, trips 14, trip_countries 16|검토 차단·여행·방문 모의 요청|6-4~5 → db.get_connection. 018_independent_review:68의 review_018.load_reviews는 services.reviews.load_reviews로 전환|
|018_expand_mysql 9, visit_mysql 1, trip_urls 2, visit_delete 2|connect, route_connection, observed_connection 또는 이미 연 writer를 주입하는 실제 격리 연결|해당 라우트 이동과 함께 db.get_connection 호출을 같은 픽스처로 연결. autocommit·스레드별 연결·오류 주입·관측 연결 보존. 가짜 커서로 대체 금지|
|직접 수 외 018_access_guard:354, check_legacy_faults:70|patch.object(app, 'get_connection') 및 guards.app의 속성|검토 전용 차단 구간에만 db.get_connection 미호출 단언. 변형 검사에서는 실제 웹 호출이 사용하는 db.get_connection을 임시 모듈 함수로 대체하고 가드 직접 호출과 HTTP 양쪽의 호출 경로 확인|
|테스트 안의 관측 함수·문자열 변형|coverage_races:282·292, 018_expand_mysql:326·405, trip_countries:113, trip_urls의 read_then_wait, check_coverage_faults의 대체 문자열|검토 저장과 조회는 services.reviews, 목적지 잠금은 repositories.locks, 기간 판정과 링크 읽기는 services.visits, 이름 검사·이름 잠금은 repositories.masters. 옛 이름을 새로 만드는 create=True 금지|

**비의도적 연결 방지와 카운터**

1. 6-0에서 원본 ID·scenario·요청 순번·스레드별로 연결 시도/성공, 실제 드라이버 호출, 대상 함수, 커서·거래 종료 기록을 고정한다. 각 테스트에서 패치 전에 원본 함수를 잡아 둔다. 전환 중 아직 app.get_connection을 사용하는 요청과 이미 이동한 요청은 별도 카운터로 계측한다. 같은 응답 큐를 두 번 소비하지 않는다. 옛 경로만 사용하는 요청은 (기준 n, 0), 이전 완료 요청은 (0, 기준 n)이어야 한다. n은 원본 요청의 연결 시도 수다. 예를 들어 정상 단일 조회는 1, 검토 전용 일반 요청은 0, 정상 재조회까지 도달한 잠금 실패 요청은 2다. 두 곳을 무조건 같은 응답으로 덮어 잘못된 경로가 통과하지 않도록 반대 경로는 호출 즉시 실패시킨다. 혼합 테스트는 요청 단위로 전환한다. 옛 별칭 제거 후에는 부재도 확인한다.
2. **모의 전용**은 별도 범위에서 실제 드라이버 진입을 금지한다. 이미 로딩된 직접 별칭까지 조사하고 pymysql.connect와 실제 Connection.connect 진입을 소켓 생성 전 차단한다. 예외가 앱에서 소비돼도 차단 카운터가 1 이상이면 실패다. Flask의 루프백 HTTP 통신은 유지한다. 패치는 서버 스레드가 끝날 때까지 적용하고 finally에서 원래 객체로 복원한다. 동일 프로세스에서 실제 연결 시험과 동시에 켜지 않는다.
3. **격리 통합**은 [private_mysql](../../../tests/run_regression.py)의 실제 PyMySQL을 계속 사용한다. 127.0.0.1·할당 포트만 허용하고 기본 개인 포트·외부 호스트·소켓·설정 파일 우회는 연결 전에 거부한다. 서버 준비·관리 연결과 요청 연결을 따로 세고 요청용 스키마는 해당 픽스처 명단과 대조한다. 서버 UUID 확인은 관리 연결에서 수행해 업무 연결의 첫 SQL과 격리 설정을 바꾸지 않는다. test_018_access_guard의 실제 _verify, 타임아웃·캐시·재기동 검증, 실제 두 워커와 잠금 관측 연결을 유지한다. 격리 서버 미기동은 오류다.
4. **정량 기준** — 유효한 통계 요청 1건은 연결 1·load_dashboard 1, 연결 실패 주입은 시도 1·성공 0·조회 0이다. test_dashboard_018_http의 공백 포함 특수 날짜 2건은 연결 0, test_h2_review_only_offline_mode_is_not_legacy_ui는 검토 GET 1·load_reviews 1 후 카운터를 기록하고 차단 3건은 각각 0이다. G-10의 (load_reviews, save_review)는 after_lookup (1,0), after_commit (0,0), review_first (1,1)이다. 다른 여행 링크 두 건의 read_then_wait는 각 1회씩 장벽에 도달해야 한다. 반복·브라우저 요청은 원본과 같은 입력의 요청별 수를 사용한다.
5. **검출 시험** — 임시 사본에서 패치 대상을 옛 별칭에만 남기기, 바인딩 복사로 패치 우회, 연결 1회 추가, 검사 함수 건너뛰기, 격리 대상 불일치를 각각 주입한다. 사전 차단 또는 해당 카운터 불일치로 지정 ID가 실패하고 전체 종료 코드가 비정상이어야 한다. 주소 오류 시험은 가짜 드라이버로 실제 접속 0건을 확인한다. 반대로 정상 통합 요청은 실제 SQL·잠금·최종 행이 관찰돼야 하며 실연결이 0이면 실패다. 무관한 import 오류·시간 초과는 검출 증거에서 제외한다.

### 8.3 단계 종료 기준과 중단 조건

1. [1단계 환경](01-environment.md)의 Python 3.12.14와 3.14.5 각각, 실제 Windows Edge와 별도 MySQL 9.7.0으로 검증한다. 4단계 테스트의 lower_case_table_names=1 조건과 비ASCII 이름 제한을 기록한다. 고정 패키지와 NODE_PATH를 유지한다. 기준과 비교할 소스·명단·템플릿·정적 파일·신규 패키지까지 실행 전후 해시를 대조한다. 파일 이동 후에도 156개로 고정하지 않는다.
2. 중간에는 `python -B tests/run_regression.py --mode current` 또는 migration, history, edge를 해당 범위에 맞춰 실행한다. 단계 종료 시 각 환경에서 `python -B tests/run_regression.py --mode 018-full`과 `python -B tests/check_regression_runner.py`를 실행한다. 원본 ID·하위 조건이 모두 일치하고 실패·오류·필수 Skip·누락 0, 독립 Edge 4종(city-period, detail-close, calendar-filters, travel-filters)과 실행기 자체 검사 5건 통과를 요구한다.
3. tests/check_legacy_cleanup.py의 3단계 기준 대조는 유지한다. 이번 구조 변경의 전후 비교는 별도로 4단계 종료본과 같은 화면·입력을 사용한다. check_legacy_faults.py의 21종과 check_phase4_mutations.py의 제품 등 17종·관측 24종·명단 6종, check_coverage_faults.py force와 check_qa_guard.py의 종료·자원 정리, check_calendar_qa.py의 오류 주입 3종·유휴 연결·5회 반복을 기존 증빙과 대조한다. 정상 실행과 의도한 실패 로그를 분리한다.
4. 잠금 검증은 임의 대기 대신 두 연결과 관측 연결, Event 및 실제 대기 정보로 재현한다. G-04 조건별 최종 행과 피해 거래 취소, G-10 국가·도시별 순서, G-13 후속 정상 저장을 확인한다. 동일 시점의 클라이언트 응답과 별도 연결의 최종 DB 상태 모두 일치해야 한다.
5. 테스트가 원래 실패를 가리거나 같은 입력에 다른 결과가 나오면 그 묶음에서 중단한다. 원본 로그를 보존하고 구조 이전·환경·기존 결함을 구분한다. 기대값 완화, 잠금 대기 연장, 선택적 Skip으로 해결하지 않는다. 직전 통과 묶음의 코드·라우트 등록·테스트 참조·정적 파일을 함께 복구하고 같은 격리 데이터를 다시 만든다. DB 역마이그레이션은 필요 없다. 사용자 작업 파일은 덮어쓰지 않는다.

### 8.4 범위 밖과 승인 사항

[기술 부채](../16-debt.md)의 Q1·Q2 통계 안내, Q3 동시 도시 등록 교착, Q4 긴 한글명 오류는 기존 미해결 상태다. 최초 달력 간헐 실패의 원인을 확정하지 않으며 travel-filters·detail-close 오류 은폐 위험도 별도 추적한다. 인증·배포·debug 설정, 인덱스·스키마·VIEW, 캐시 정책, 목적 집계식, 기존 UI 문구 변경을 포함하지 않는다. 장기적인 통합 패키지화, 쿼리 최적화, JS 도구 체인 도입도 이번 범위 밖이다.

6단계 서버 분리 순서, 7단계 화면 분리 순서와 테스트 검증 위치 이전 계획을 승인했다. 저장소 외부에서 기존 Python 함수 경로를 직접 import하는지와 브라우저 외부 소비자는 정적 분석만으로 확정할 수 없다. 외부 소비처가 확인되면 삭제 전에 별도 호환 범위를 협의한다. 구현은 별도 착수 승인 후 진행한다.

<a id="functions"></a>
## 부록 A. 함수별 이동 및 호출 대조표

기준 SHA 루트 Python의 최상위 함수 정의 전수. C·S·R은 controllers·services·repositories 폴더이고 점 뒤는 파일명(.py 생략)이다. 화살표는 요청과 책임 분배를 뜻한다. 기존 라우트 이름은 C의 함수명으로 보존하고 S·R의 세부 동작은 3~4절과 함께 읽는다. 마지막 열은 소스 구문에서 호출한 프로젝트 함수명과 내부 함수명이다. 분기에 따라 실행 여부가 달라지며 요청 훅·라우팅·콜백·동적 호출·라이브러리 메서드와 SQL은 별도다. 내부 함수는 표시된 바깥 함수와 묶되 아래 명시한 분할을 우선한다.

### [app.py](../../../app.py) · 2698행 · 63개

|정의행·함수|현행 URL 또는 내부 정의|목표 위치·경로|현재 호출 이름|
|---|---|---|---|
|17 `review_only_018`|—|app.review_only_018|—|
|25 `purpose_context`|—|app.purpose_context|—|
|31 `invalidate_failed_schema`|—|app.invalidate_failed_schema|invalidate_on_error|
|36 `incompatible_database`|—|app.incompatible_database|—|
|49 `reject_new_special_dates`|—|app.reject_new_special_dates|—|
|67 `format_average_score`|—|C.inputs.format_average_score|—|
|85 `page_error`|—|app.page_error|—|
|93 `master_018_values`|—|S.masters.master_018_values|map_code|
|108 `valid_visit_statuses`|—|purpose_018.valid_visit_statuses|—|
|112 `validate_region_id`|—|S.masters.validate_region_id → R.masters.lock_region|—|
|130 `parse_date`|—|S.periods.parse_date|—|
|140 `parse_optional_date`|—|S.periods.parse_optional_date|parse_date|
|149 `outside_country_period`|—|S.periods.outside_country_period|safe_date|
|156 `visit_period_conflicts`|—|S.periods.visit_period_conflicts|—|
|166 `has_visit_period_conflict`|—|S.visits.has_visit_period_conflict → R.visits.list_periods|visit_period_conflicts|
|190 `calculate_stayed_day`|—|S.periods.calculate_stayed_day|—|
|197 `home`|`GET /`|C.explore.home → index.html|—|
|202 `travel`|`GET /travel`|C.explore.travel → travel.html|—|
|207 `dashboard_page`|`GET /dashboard`<br>`내부 optional_number, flag`|C.stats.dashboard_page → S.stats.dashboard → R.stats.load_dashboard, dashboard_018.build_dashboard|detail_filter_ids, optional_number, flag, get_connection, load_dashboard, invalidate_on_error, build_dashboard|
|278 `review_visits_018`|`GET/POST /dashboard/reviews`|C.stats.review_visits_018 → S.reviews.list_candidates / S.reviews.decide → S.reviews.load_reviews, S.reviews.save_review|get_connection, begin_018_write, lock_018_destinations, load_reviews, save_review|
|312 `vary_calendar_results`|—|app.vary_calendar_results|—|
|319 `calendar_page`|`GET /calendar`|C.explore.calendar_page → S.explore.month → R.explore.fetch_calendar_rows, calendar_view.build_month|detail_filter_ids, get_connection, invalidate_on_error, build_month|
|376 `travel_options`|`GET /api/travel/options`|C.explore.travel_options → S.explore.options → R.explore.load_options|get_connection, invalidate_on_error|
|426 `detail_filter_ids`|—|C.inputs.detail_filter_ids|travel_filter_ids|
|430 `travel_filter_ids`|—|C.inputs.travel_filter_ids|—|
|443 `travel_search`|`GET /api/travel/search`<br>`내부 score_bound, placeholders`|C.explore.travel_search → S.explore.search → R.explore.resolve_country_ids, R.explore.search_records|score_bound, valid_visit_statuses, detail_filter_ids, placeholders, get_connection, invalidate_on_error, format_average_score|
|645 `countries`|`GET /countries`|C.masters.countries → S.masters.list_countries → R.masters.fetch_country_page|valid_visit_statuses, get_connection|
|738 `country_name_exists`|—|R.masters.country_name_exists|—|
|754 `lock_country_names`|—|R.masters.lock_country_names|—|
|762 `check_country_name`|`GET /countries/add/check-name`<br>`GET /countries/<int:country_id>/edit/check-name`|C.masters.check_country_name → S.masters.check_name → R.masters.country_name_exists|get_connection, country_name_exists|
|777 `add_country`|`GET/POST /countries/add`|C.masters.add_country → S.masters.country_form / S.masters.save_country → R.masters.insert_country|get_connection, master_018_values, lock_country_names, country_name_exists, validate_region_id|
|842 `edit_country`|`GET/POST /countries/<int:country_id>/edit`|C.masters.edit_country → S.masters.country_form / S.masters.save_country → R.masters.load_country, R.masters.update_country, R.masters.fetch_linked_trips, R.masters.fetch_cities|get_connection, lock_country_names, master_018_values, country_name_exists, validate_region_id, group_scored_visits|
|1008 `locations`|`GET /locations`|C.masters.locations → S.masters.list_locations → R.masters.fetch_location_page|valid_visit_statuses, get_connection|
|1126 `location_name_exists`|—|R.masters.location_name_exists|—|
|1149 `check_location_name`|`GET /locations/add/check-name`<br>`GET /locations/<int:location_id>/edit/check-name`|C.masters.check_location_name → S.masters.check_name → R.masters.location_name_exists|get_connection, location_name_exists|
|1165 `add_location`|`GET/POST /locations/add`|C.masters.add_location → S.masters.location_form / S.masters.save_location → R.masters.insert_location|get_connection, master_018_values, location_name_exists, validate_region_id|
|1252 `edit_location`|`GET/POST /locations/<int:location_id>/edit`|C.masters.edit_location → S.masters.location_form / S.masters.save_location → R.masters.load_location, R.masters.update_location|get_connection, master_018_values, location_name_exists, validate_region_id, group_scored_visits|
|1405 `group_scored_visits`|—|S.masters.group_scored_visits|—|
|1413 `trip_modal_context`|—|C.inputs.trip_modal_context|—|
|1430 `detail_submission`|—|C.inputs.detail_submission|—|
|1434 `load_timeline`|—|R.visits.load_timeline|—|
|1478 `timeline_order`|—|S.visits.timeline_order|—|
|1504 `save_city_order`|`POST /trips/<int:trip_id>/city-order`|C.visits.save_city_order → S.visits.reorder → R.trips.lock_visit_trip, R.visits.load_timeline, R.visits.update_order|get_connection, load_timeline, group_trip_cities, timeline_order, invalidate_on_error|
|1547 `group_trip_cities`|—|S.visits.group_trip_cities|—|
|1575 `country_delete_block`|—|S.visits.country_delete_block → R.visits.lock_country_visits, R.visits.lock_child_visits|group_trip_cities|
|1612 `score_visit`|`POST /trips/<int:trip_id>/visits/<kind>/<int:visit_id>/score`|C.visits.score_visit → S.visits.save_score → R.trips.lock_visit_trip, R.visits.lock_visit, R.visits.write_score|get_connection, invalidate_on_error, detail_submission|
|1664 `visit_conflict`|—|S.visits.visit_conflict · C.visits 응답|detail_submission|
|1670 `confirm_city_change`|—|S.visits.confirm_city_change · C.visits 응답|digest, visit_conflict, confirm_score_removal, detail_submission|
|1702 `confirm_score_removal`|—|S.visits.confirm_score_removal · C.visits 응답|detail_submission|
|1716 `delete_trip_visit`|`POST /trips/<int:trip_id>/visits/delete`|C.visits.delete_trip_visit → S.visits.delete_visit → R.trips.lock_visit_trip, R.visits.get_destination, R.visits.get_score, R.visits.delete_visit|detail_submission, get_connection, begin_018_write, lock_018_destinations, load_details, visit_conflict, country_delete_block, invalidate_on_error|
|1806 `begin_018_write`|—|R.locks.begin_018_write|—|
|1813 `lock_018_destinations`|—|R.locks.lock_018_destinations|—|
|1821 `lock_018_trip_destinations`|—|R.locks.lock_018_trip_destinations|lock_018_destinations|
|1828 `visit_purpose_input`|—|S.visits.visit_purpose_input|purpose|
|1833 `check_018_reviews`|—|S.reviews.check_018_reviews · 호출자가 취소와 응답 담당|verify_trip_reviews, verify_country_and_children, verify_new_reviews, detail_submission|
|1857 `update_trip_urls`|`POST /trips/<int:trip_id>/urls`|C.visits.update_trip_urls → S.visits.replace_trip_urls → R.trips.lock_trip, S.visits.load_trip_urls, R.links.save_trip_urls|get_connection, load_trip_urls, parse_trip_urls, save_trip_urls, invalidate_on_error|
|1899 `trip_detail`|`GET/POST /trips/<int:trip_id>`|C.visits.trip_detail → S.visits.read_detail → R.trips.get_trip → 저장 시 S.visits.save_country_visit → R.visits.insert_country_visit / R.visits.update_country_visit, 조회·재표시 시 R.visits.load_timeline|get_connection, begin_018_write, trip_modal_context, parse_optional_date, visit_purpose_input, has_visit_period_conflict, calculate_stayed_day, lock_018_destinations, outside_country_period, detail_submission, confirm_score_removal, invalidate_review, reconsider_review, check_018_reviews, load_timeline, load_details, load_trip_urls, invalidate_on_error, trip_detail, group_trip_cities, timeline_order|
|2142 `trip_locations`|`GET/POST /trips/<int:trip_id>/countries/<int:country_id>/locations`|C.visits.trip_locations → S.visits.read_locations → 저장 시 R.trips.lock_visit_trip → R.visits.get_trip_country, R.visits.list_parents → 저장 시 S.visits.save_city_visit → R.visits.insert_city_visit / R.visits.update_city_visit, R.visits.update_memo, R.links.save_urls|get_connection, begin_018_write, parse_optional_date, load_details, visit_conflict, visit_purpose_input, classify_parent, parse_details, detail_submission, outside_country_period, has_visit_period_conflict, calculate_stayed_day, lock_018_destinations, confirm_city_change, invalidate_review, reconsider_review, check_018_reviews, save_urls, invalidate_on_error, trip_locations|
|2428 `trips`|`GET /trips`|C.trips.trips → S.trips.list_trips → R.trips.fetch_trips|parse_date, get_connection|
|2503 `calendar_visibility`|—|S.trips.calendar_visibility|—|
|2511 `add_trip`|`GET/POST /trips/add`|C.trips.add_trip → S.trips.create_trip → R.trips.insert_trip|parse_date, purpose, calendar_visibility, calculate_stayed_day, get_connection|
|2565 `edit_trip`|`GET/POST /trips/<int:trip_id>/edit`|C.trips.edit_trip → S.trips.edit_trip → R.trips.get_trip, R.trips.update_trip|trip_modal_context, get_connection, begin_018_write, parse_date, purpose, calendar_visibility, calculate_stayed_day, lock_018_trip_destinations, invalidate_trip_reviews, reconsider_trip_reviews, check_018_reviews, detail_submission|
|2669 `delete_trip`|`POST /trips/<int:trip_id>/delete`|C.trips.delete_trip → S.trips.delete_trip → R.trips.lock_trip, R.trips.mark_deleted|get_connection, begin_018_write, lock_018_trip_destinations, invalidate_trip_reviews|

### [calendar_view.py](../../../calendar_view.py) · 83행 · 1개

|정의행·함수|현행 URL 또는 내부 정의|목표 위치·경로|현재 호출 이름|
|---|---|---|---|
|6 `build_month`|`내부 actual_rows, matches`|calendar_view.build_month|actual_rows, matches|

### [config.py](../../../config.py) · 20행 · 0개

설정 상수만 유지한다.

### [dashboard.py](../../../dashboard.py) · 99행 · 8개

|정의행·함수|현행 URL 또는 내부 정의|목표 위치·경로|현재 호출 이름|
|---|---|---|---|
|17 `valid_range`|—|dashboard.valid_range|—|
|22 `overlap_year`|—|dashboard.overlap_year|valid_range|
|26 `date_years`|—|dashboard.date_years|valid_range|
|32 `days_in_year`|—|dashboard.days_in_year|overlap_year|
|40 `duration`|—|dashboard.duration|—|
|44 `percent`|—|dashboard.percent|—|
|48 `mean`|—|dashboard.mean|—|
|52 `highlight`|`내부 largest`|dashboard.highlight|valid_range, duration, largest|

### [dashboard_018.py](../../../dashboard_018.py) · 316행 · 7개

|정의행·함수|현행 URL 또는 내부 정의|목표 위치·경로|현재 호출 이름|
|---|---|---|---|
|13 `load_dashboard`|—|R.stats.load_dashboard · dashboard_018에서 재노출|—|
|41 `master_status`|—|dashboard_018.master_status|rollup|
|51 `groups`|—|dashboard_018.groups|—|
|58 `country_events`|—|dashboard_018.country_events|—|
|94 `rank`|`내부 key`|dashboard_018.rank|groups, mean, visit_events|
|120 `ratings`|—|dashboard_018.ratings|mean, percent|
|129 `build_dashboard`|`내부 geographic, fits, revisit, review_in_year`|dashboard_018.build_dashboard|safe_date, normalize_visit, review_candidates, duplicate_ids, country_events, date_years, geographic, fits, master_status, rollup, groups, rank, valid_range, duration, days_in_year, first_groups, visit_events, percent, highlight, periods_may_overlap, review_in_year, mean, ratings, revisit|

### [db.py](../../../db.py) · 162행 · 6개

|정의행·함수|현행 URL 또는 내부 정의|목표 위치·경로|현재 호출 이름|
|---|---|---|---|
|32 `invalidate_on_error`|—|db.invalidate_on_error|—|
|41 `_require`|—|db._require|—|
|46 `_review`|—|db._review|_require|
|72 `_check_schema`|—|db._check_schema|_require, _review|
|105 `_verify`|—|db._verify|_check_schema|
|132 `get_connection`|—|db.get_connection|invalidate_on_error, _verify|

### [purpose_018.py](../../../purpose_018.py) · 274행 · 15개

|정의행·함수|현행 URL 또는 내부 정의|목표 위치·경로|현재 호출 이름|
|---|---|---|---|
|18 `purpose`|—|purpose_018.purpose|—|
|26 `effective_purpose`|—|purpose_018.effective_purpose|purpose|
|30 `rollup`|—|purpose_018.rollup|—|
|35 `map_catalogue`|—|purpose_018.map_catalogue|—|
|40 `map_code`|—|purpose_018.map_code|map_catalogue|
|48 `safe_date`|—|purpose_018.safe_date|—|
|52 `normalize_visit`|—|purpose_018.normalize_visit|safe_date|
|123 `first_groups`|—|purpose_018.first_groups|—|
|140 `classify_parent`|—|purpose_018.classify_parent|safe_date|
|157 `review_key`|—|purpose_018.review_key|—|
|161 `periods_may_overlap`|—|purpose_018.periods_may_overlap|—|
|169 `intersect_years`|—|purpose_018.intersect_years|periods_may_overlap|
|184 `review_candidates`|—|purpose_018.review_candidates|review_key, periods_may_overlap, intersect_years|
|228 `duplicate_ids`|—|purpose_018.duplicate_ids|—|
|242 `visit_events`|—|purpose_018.visit_events|—|

### [review_018.py](../../../review_018.py) · 114행 · 11개

|정의행·함수|현행 URL 또는 내부 정의|목표 위치·경로|현재 호출 이름|
|---|---|---|---|
|6 `prepare_reviews`|—|review_018.prepare_reviews · 현 위치 유지|normalize_visit, review_candidates|
|18 `load_reviews`|—|S.reviews.load_reviews → R.stats.load_dashboard, review_018.prepare_reviews|load_dashboard, prepare_reviews|
|30 `save_review`|—|S.reviews.save_review → R.reviews.delete_decision / R.reviews.upsert_decision|periods_may_overlap|
|53 `invalidate_review`|—|R.reviews.invalidate_review|—|
|58 `reconsider_review`|—|R.reviews.reconsider_review|—|
|64 `reconsider_trip_reviews`|—|R.reviews.reconsider_trip_reviews|—|
|69 `invalidate_trip_reviews`|—|R.reviews.invalidate_trip_reviews|—|
|74 `verify_new_reviews`|`내부 matches, key`|S.reviews.verify_new_reviews|verify_reviews|
|87 `verify_trip_reviews`|—|S.reviews.verify_trip_reviews|verify_reviews|
|93 `verify_country_and_children`|—|S.reviews.verify_country_and_children|verify_reviews|
|101 `verify_reviews`|—|S.reviews.verify_reviews|load_reviews, save_review|

### [trip_urls.py](../../../trip_urls.py) · 51행 · 3개

|정의행·함수|현행 URL 또는 내부 정의|목표 위치·경로|현재 호출 이름|
|---|---|---|---|
|7 `load_trip_urls`|—|S.visits.load_trip_urls → R.links.fetch_trip_urls|digest|
|15 `parse_trip_urls`|—|trip_urls.parse_trip_urls|validate_link|
|35 `save_trip_urls`|—|R.links.save_trip_urls|—|

### [visit_details.py](../../../visit_details.py) · 151행 · 6개

|정의행·함수|현행 URL 또는 내부 정의|목표 위치·경로|현재 호출 이름|
|---|---|---|---|
|10 `valid_url`|—|visit_details.valid_url|—|
|32 `parse_details`|`내부 retained_date`|visit_details.parse_details|retained_date, validate_link|
|81 `validate_link`|—|visit_details.validate_link|valid_url|
|97 `load_details`|—|S.visits.load_details → R.links.fetch_visit_urls|digest|
|128 `digest`|—|visit_details.digest|—|
|132 `save_urls`|—|R.links.save_urls|—|
