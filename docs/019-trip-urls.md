# 019 여행별 외부 링크

여행 상세의 여행 메모 아래에서 링크를 관리한다. 간략 상세 팝업, 여행 등록·수정 폼, 방문 도시의 날짜별 링크는 각자 기존 동작을 유지한다. TRIP, WORK, LIFE, PICK 모두 사용 가능하다. 018 검토 전용 모드에서는 기존 유지보수 차단을 따른다.

## 배포와 복구

1. 대상 스키마와 백업을 확인한다. 016까지 적용된 DB 또는 018 확장 DB에서 `trip_list.trip_id`는 부호 있는 INT이고 테이블 엔진은 InnoDB여야 한다. 019는 018 변환이나 기능 플래그 변경을 수행하지 않는다.
2. [019 DDL](../migrations/019_trip_url.sql)을 한 번 적용한다. 기존 테이블이 있으면 재실행하지 말고 정의를 대조한다. MySQL DDL은 암시적으로 커밋된다.
3. 앱과 정적 파일을 함께 배포한다. 여행 상세에서 빈 목록, 링크 저장 및 새로고침, 기존 도시 링크를 확인한다. 배포 중 테이블이 아직 없으면 상세 페이지는 링크 영역을 생략하고 형식이 유효한 저장 요청은 503을 반환한다. 다른 조회 오류는 숨기지 않는다.
4. 앱을 되돌릴 때는 먼저 이전 앱과 정적 파일로 복구한다. 테이블은 남겨도 된다. 제거가 필요하면 쓰기를 중지하고 URL 데이터를 별도 백업해 복원 가능성을 확인한다. [롤백 SQL](../migrations/rollback/019_trip_url.sql)은 저장한 여행 URL 전체를 삭제한다. 재적용만으로 데이터가 복원되지 않는다.

여행을 소프트 삭제하면 링크를 보존하고 조회·쓰기를 차단한다. 부모를 물리 삭제하거나 PK를 변경할 때 019 FK는 CASCADE를 사용한다. 다른 방문 테이블의 FK가 부모 작업 자체를 제한할 수 있다.

## 저장 계약

`POST /trips/<trip_id>/urls`에 `trip_urls_version`과 JSON 배열 문자열 `urls`를 각각 한 번 전송한다. 배열의 행에는 기존 행의 정수 id 또는 신규 행의 null, 선택 title, 필수 url, 선택 platform을 넣는다. 플랫폼은 blog, instagram, youtube, map, other 중 하나이며 기본값은 other다. 제목 150자, HTTP(S) 주소 2,048자와 기존 016 검증을 공유한다. 동일 URL은 허용한다. 별도 개수 제한은 없고 요청 크기 제한은 적용된다.

목록 전체를 교체하는 계약이다. 요청에 없는 기존 ID는 삭제되며 빈 배열은 전체 삭제다. 화면은 초기 목록 개수를 검증하고 기존 링크를 모두 지울 때 확인을 받는다. 다른 여행의 ID나 중복 ID, 목록 누락 및 형식 오류는 422로 거부한다. 배열 순서대로 0부터 순번을 부여하고 변경된 행만 쓴다.

모든 쓰기는 새 트랜잭션에서 활성 부모 행을 먼저 잠근다. REPEATABLE-READ의 첫 일반 읽기를 부모 잠금 이후에 수행해 최신 목록의 버전을 비교한다. 기존 목록과 정렬 순서가 달라지면 409로 롤백한다. 잠금 대기 초과나 데드락도 409를 반환한다. 삭제된 여행은 404다. 여행명이나 도시 링크의 변경은 여행 URL 버전을 무효화하지 않는다. 별도 조회로 방문 집계에 URL 행이 섞이지 않는다.

## 개발자 검증

개인 DB 연결을 사용하지 않는다. [기존 격리 환경 설명](018-verification.md)을 참고해 폐기 가능한 서버의 포트와 데이터 디렉터리를 검증한 뒤 unittest 전체를 실행한다. [019 MySQL 및 입력 검증](../tests/test_trip_urls.py)과 [019 실제 Edge](../tests/trip-urls-edge.cjs)는 전체 실행에 포함된다. 선택 환경 변수 `TRIP_URL_SCREENSHOTS`에 기존 폴더를 지정하면 합성 여행의 상세 및 편집 화면을 1440, 390, 320px로 저장한다.

기존 독립 Edge 스크립트는 별도로 실행한다. city-period는 자체 화면을 사용한다. detail-close, calendar-filters, travel-filters에는 각각 격리 서버의 루트, /calendar, /travel 주소를 전달한다. 필터 검증에는 지역, 복수 여행과 국가, 해당 국가와 같은 여행에 연결된 도시 및 기간 데이터가 필요하다.

## 019 시나리오와 검증 근거

75개 시나리오는 입력값별 하위 검증과 기존 회귀를 함께 사용한다. 시나리오 수와 unittest 메서드 수는 다르다.

| 범위 | 주요 검증 근거 |
|---|---|
| DB-01~09 | test_schema_matches_016, test_migration_and_missing_schema, test_all_types_and_review_mode |
| URL-01~12 | test_diff_and_counts, test_parallel_saves, test_trip_urls_in_edge |
| VAL-01~16 | LinkValidation, test_reject_malformed_and_foreign_ids, test_trip_urls_in_edge |
| TX-01~12 | test_prior_snapshot_and_stale_edits, test_parallel_saves, test_parallel_city_and_trip_links, test_rollback_after_partial_write, test_delete_wins_against_waiting_writer, test_writer_wins_against_delete, test_diff_and_counts |
| UI-01~16 | trip-urls-edge.cjs, visit-details-edge.cjs 및 아래 화면 확인 |
| REG-01~10 | 기존 전체 회귀와 독립 Edge 4종, test_diff_and_counts, test_all_types_and_review_mode |

잠금 오류 1205와 1213은 실제 DB에서 일부 쓰기를 마친 뒤 오류를 주입해 롤백을 확인한다. 두 탭의 충돌과 여행 간 경합은 별도 연결로 검증한다. 합성 데이터로 016 링크, 방문·평점 행, 방문 횟수 뷰, 대시보드 입력 및 018 목적별 뷰를 대조한다.

| Edge 뷰포트 | 여행 메모 아래 | 링크 관리 팝업 |
|---|---|---|
| 1440 × 900 | [상세](019-evidence/detail-1440.png) | [편집](019-evidence/editor-1440.png) |
| 390 × 900 | [상세](019-evidence/detail-390.png) | [편집](019-evidence/editor-390.png) |
| 320 × 900 | [상세](019-evidence/detail-320.png) | [편집](019-evidence/editor-320.png) |

## 개발자 검증 결과

기준 main `46236dae437578b994db005a4180f19fce5f3576`에서 기존 243개가 모두 통과했다. Windows 내장 Python 3.12.13, 격리 MySQL 9.7.0 REPEATABLE-READ, Edge 159.0.4402.78 환경에서 최종 257개가 116.767초에 통과했다. 실패·오류·Skip은 각각 0개다. 실행한 테스트 이름을 대조해 기존 243개와 신규 14개를 확인했다. 별도 실행한 city-period, detail-close, calendar-filters, travel-filters의 종료 코드는 모두 0이다. 화면은 데스크톱 Edge의 뷰포트 검증이며 개인 DB를 사용하지 않았다.

초기 검증에서 서로 다른 여행의 동시 저장 중 409가 발생했다. 자식 범위 잠금을 제거하고 부모 잠금 후 최초 일반 조회를 수행하도록 변경했다. CASCADE는 기존 방문 FK의 영향을 받지 않는 별도 여행으로 검증했다. 초기화 실패는 정상 페이지 응답의 목록만 비워 재현했다.
