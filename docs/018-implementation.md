# 018 구현 후보 / 독립 검증 인계

기준: main `c040f6355002ce0d7fa526bf9a854131fddac41f`.
**배포 승인 아님.** 개인 DB 및 main 변경 금지. 전환 플래그 기본값 OFF.
기존 017 앱을 켜 둔 상태에서 018 데이터/VIEW 전환을 하지 않는다.

## 작업 순서

1. 017 스냅샷·백업 및 복원 검증. 테이블/VIEW/평가/메모/URL/순서/숨김 및 집계 대조 자료를 별도 저장한다.
2. 지도 프로토타입: [018-map.md](018-map.md). 실제 242개 ADM0_A3 코드 목록 제공. 사용자가 직접 국가별 코드 선택.
3. 격리 DB에서만 `python -m scripts.migrate_018 --database RESTORED_SCHEMA --backup VERIFIED_DUMP.sql --offline-confirmed prepare --life-id LIFE_ID --work-id WORK_ID` 실행.
   - LIFE ID는 기존 특수 종료일 행 목록과 정확히 일치해야 한다. WORK는 명시 ID, 나머지 기존 여행은 TRIP. 작업자가 실제 출장 기록을 먼저 검토한다.
   - 국가/도시 마스터 STAY→WORK, WANT→PICK 및 pick_yn=Y. 개별 목적은 임의 추정하지 않는다.
   - 018 스키마, LIFE 이관, 도시 FK 백필, 검토 테이블 및 VIEW 생성. JSON 리포트/종료 코드 2는 게이트 미통과.
4. 복원 DB에 한해서만 DB 환경 변수를 연결하고 `TRAVEL_018_ENABLED=1`로 테스트 앱 실행. `/dashboard/reviews`에서 LIFE 중복 후보 확정/독립/해제.
   - 미검토는 잠정 포함. 통계 영향 가능성이 있는 후보는 보수적으로 모든 중첩 후보를 Block 처리한다.
   - 미귀속 도시의 기본 목적과 잠재 국가 목적이 다르면 Block. 그 외는 Warn. NULL FK는 미확정이며 아무 국가 목적도 상속하지 않는다.
   - 국가 또는 여행 목적 변경에 의해 영향받는 검토 관계는 삭제하고 다시 후보화한다. 단, 신규 방문 확인 대화와 달리 여행 자체 유형 변경은 검토 큐에서 후속 검토가 필요하다.
5. `python -m scripts.migrate_018 --database RESTORED_SCHEMA gate` 실행. 코드의 데이터 게이트와 별도로 기존/신규 테스트, 복원·행 비교, 실제 화면/동작 증거를 확인한다.
6. 독립 검증 승인 이후에만 운영 백업·오프라인 전환 작업 실시. 중간 불일치 시 백업 복원 및 c040f63 앱 재시작. 018 data/view 전환 이후에는 구버전 쓰기 허용 금지(플래그 OFF만으로 DB를 롤백할 수 없음).
7. 실제 컬럼 폐기는 별도 승인/별도 마이그레이션. `python -m scripts.migrate_018 --database RESTORED_SCHEMA --backup VERIFIED_DUMP.sql --offline-confirmed contract --independent-verification-passed`로 리허설. 독립 검증자가 모든 VIEW/API/앱 참조·사용자 DB 추가 객체를 검사한 이후만 실행. derived compatibility alias는 physical flag가 아니다. NOT NULL FK 승격은 이번 범위 아님.

## 테스트

- `python -m unittest discover -s tests -v` (기존 테스트까지 모두)
- 실제 MySQL 격리 통합: README의 TRAVEL_TEST_MYSQL, TRAVEL_TEST_MYSQL_BIN 및 브라우저 옵션. 모든 기존 195개와 신규 통합은 skip 없이 실행 또는 환경별 동등 검증 필요.
- `node tests/world-map-ssr.cjs`는 Node SSR 검증이고 실제 Edge 브라우저 검증 대체 아님.
- 신규 AC-01/02/03/05 집계 단위 테스트, AC-04 HTTP 오류 회복 테스트, 복합 FK/이관/상속/VIEW 통합 테스트와 지도 자산 테스트 추가.
- 018 모드는 격리 DB에서 명시적으로 활성화한다. 017 회귀는 기본 모드에서 실시하며 018 모드에서도 화면/CRUD/무결성의 동일 회귀 시나리오를 별도로 실행한다.

## 검증자 집중 확인

- 018 실제 MySQL SQL 실행, SQL mode/VIEW 권한/제약, 이관 재실행 및 복원 리허설.
- 기존 여행·국가·도시 데이터 보존(평가·메모·URL 및 정렬).
- 다중 동일 국가 도시 선택, 미확정 NULL, 교차 여행/국가 차단, LIFE 도시 백필.
- 연결 CRUD, 삭제·목적 변경 때 관계 재검토 및 ∞ 해제, 미검토 경고 일관성.
- 대시보드 연도·숨김 상태·지역 DB 503 복구, 국가/도시 랭킹 vs 재방문 이벤트.
- 전환 후 실제 방문만 PICK 배제, 기존 마스터 상태의 TRIP/WORK 호환 표시 및 순수 PICK 수.
- 지도 HKG/MAC/TWN 독립, 소국 마커, 누락 국가 목록 클릭, Edge PC·모바일 레이아웃.
- 실제 사용자 데이터에 대한 게이트와 맵 코드 입력은 리허설/사용자 승인 필요.

## 이번 실행 결과

Linux 작업 환경에서 기준 195개 테스트 중 141개 통과, 54개 skip. 018 작성 후 전체 216개 중 159개 통과, 57개 skip, 실패/오류 0. MySQL 서버와 Chromium/Edge 실행 파일 부재로 실제 DB/브라우저 통합은 미검증. 실제 개인 DB 연결·백업·이관·컬럼 DROP 없음. 배포 게이트 통과 판정 금지.
