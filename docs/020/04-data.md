# DB 구조 및 데이터 흐름 이해 가이드

> **6단계 독립 QA 보완** · 방문 저장의 거래(한꺼번에 확정하거나 취소하는 작업 단위)는 read_detail·read_locations에서 연 연결 안에서 처리한다. save_country_visit·save_city_visit는 그 연결과 커서를 받아 성공 시 commit으로 확정한다. 확인이 필요하면 확인 함수나 저장 함수가 rollback으로 취소한다. 마지막 close는 바깥 read 함수의 finally에서 실행한다. 일반 입력 오류는 같은 커서를 사용하며, 잠금 실패 1205·1213은 기존 연결을 닫은 뒤 새 연결에서 다시 읽는다. [설계서 §3.3](reports/05-mvc-design-plan.md#visit-boundary)과 tests/test_visit_mysql.py의 test_visit_details_race_and_rollback을 참조한다.
>
> [6단계 작업본](reports/06-backend.md) · 6-6 자체 검증 시점, 기준 a2fa622ca04429fc340c2931c01056398a3cd3b9. 아래 사전 분석의 이동 경로는 이 안내를 우선한다.
>
> **같은 연결에서 추적하기** · services가 연 연결의 커서(한 거래 안에서 SQL을 실행하는 객체)를 repositories로 전달한다. 여행은 trip_list, 국가·도시 방문은 trip_country_list와 trip_location_list, 여행 링크는 trip_url, 도시 링크는 trip_location_url에 저장된다. 도시 메모는 repositories/visits.py의 update_memo, 도시 링크는 repositories/links.py의 save_urls를 추적한다. 둘 중 하나가 실패하면 별도 연결에서 앞선 변경도 남지 않았는지 확인한다.
>
> 통계 조회는 trip_country_purpose_view와 trip_location_purpose_view에서 적용 목적을 읽는다. 평점은 trip_country_score와 trip_location_score, 중복 검토는 trip_country_review와 trip_location_review를 대조한다. 목록과 수치가 다르면 조회 범위와 숨김 설정을 먼저 맞춘다. [오류 8건 거래 비교](reports/06-logs/retry-order.log)의 rollback → close → open은 실패한 저장을 끝내고 표시용으로 새로 읽는 과정이다.
>
> 방문 저장 시 services/visits.py에서 repositories/locks.py의 begin_018_write 호출과 부모 행 잠금 순서를 확인한다. tests/test_018_access_guard.py의 test_transaction_boundary는 같은 커서에서 격리 수준과 롤백 결과를 확인한다. 여행 수정은 services/trips.py의 edit_trip에서 추적한다.
>
> 통계 화면에서 GET /dashboard 요청은 controllers/stats.py의 dashboard_page로 들어간다. services/stats.py의 dashboard가 연결을 열고 repositories/stats.py의 start_snapshot으로 일관된 읽기 전용 거래를 시작한다. load_dashboard는 여행·국가·도시·방문·평점·검토 자료를 같은 커서로 조회한다. 연결 종료 후 dashboard_018.build_dashboard가 집계한다. 마이그레이션 gate는 호출자가 연 연결을 사용한다. tests/test_dashboard_018_http.py와 tests/test_018_expand_mysql.py를 참조한다.
>
> 도시 추가는 services/masters.py의 save_location에서 입력을 검증하고 repositories/masters.py의 lock_country로 소속 국가를 잠근다. location_name_exists의 잠금 조회, 지역 확인, insert_location 순으로 진행한다. 수정은 load_location으로 기존 행부터 읽고 중복 검사에서 자기 ID를 제외한다. 저장과 오류 재표시는 같은 연결을 쓰고 location_form에서 닫는다.

분석 기준 `main` · `6da83ffb3e7c7d6300b75479462a809c9a42e7a1` · [전체 목차](00-index.md)

[번호부터 구분하기](#번호부터-구분하기) · [저장과 읽기](#저장과-읽기) · [숫자가 다를 때](#숫자가-다를-때)

## 번호부터 구분하기

PK는 한 행을 찾는 고유 번호이고 FK는 다른 행을 가리키는 키다. 예시로 여행 7에서 국가 3을 두 번 들르고 도시 9를 각 회차에 방문했다고 하자. trip_country_id는 두 개, trip_location_id도 두 개다. location_id는 둘 다 9다. 도시 9에 달린 메모를 찾는다고 location_id만 쓰면 어느 회차인지 모른다.

```mermaid
flowchart TD
 T[trip_list 여행 7] --> A[국가 방문 31]
 T --> B[국가 방문 32]
 A --> C[도시 방문 81]
 B --> D[도시 방문 82]
 C --> E[평가 8점]
 D --> F[평가 9점]
 T --> G[여행 링크]
 C --> H[도시 링크]
```

그림의 국가→도시는 업무상 귀속이다. 018에서 명시 연결이 가능하며 구 구조는 날짜 등을 보고 묶는다. 실제 키는 [DB 설계서 및 ERD](12-schema.md) 참조.

## 저장과 읽기

1. trips/_form.html의 여행이 trip_list에 저장되고, 방문 추가 시 별도의 방문표에 행이 생긴다. 장소를 등록하는 것만으로는 여행 방문이 생기지 않는다.
2. VIEW는 조회할 때 정의된 SQL을 실행하는 가상 표다. 두 회차가 모두 실제 방문이고 다른 기록이 없다면 location_visit_count_view.actual_visit_count는 여행 번호가 하나여서 1이다. location_score_view.score_count는 평가 두 건이라 2, 평균은 8.5다.
3. 82의 평가만 취소하면 평균 8.0, 횟수 1이다. 여행을 숨기면 달력에서 빠지지만 횟수 뷰는 그대로다. 여행을 논리 삭제하면 원본은 남고 활성 여행의 집계에서는 빠진다.

## 숫자가 다를 때

먼저 화면, 모드, 연도, 숨김 포함 여부를 맞춘다. 아래는 개인 DB에 접속할 필요 없이 격리된 예제에서 읽을 수 있는 조회문이다. 9는 가상 도시다.

```sql
SELECT v.trip_location_id, v.trip_id, t.is_deleted, t.calendar_visible_yn
FROM trip_location_list v JOIN trip_list t USING (trip_id)
WHERE v.location_id = 9 ORDER BY v.trip_id, v.trip_location_id;

SELECT actual_visit_count, visit_count, unlimited_visit_yn
FROM location_visit_count_view WHERE location_id = 9;
```

첫 결과에서 삭제 여행을 제외하고 서로 다른 여행 번호를 세어 본다. 018이면 trip_location_purpose_view에서 PICK도 제외한다. 두 번째 결과에서 무제한의 NULL은 숫자 0과 다르다. 통계만 다르면 [비즈니스 정책 정의서](14-policy.md)의 관측 연도와 중복 검토를 본다. 원인 확인 전에 물리 visit_count를 덮어쓰지 않는다.
