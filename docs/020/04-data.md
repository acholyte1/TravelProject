# DB 구조 및 데이터 흐름 이해 가이드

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
