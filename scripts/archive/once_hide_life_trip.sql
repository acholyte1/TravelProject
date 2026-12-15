-- 보관본: 개인 DB 이관 완료 2026-12-15 21:47 KST. 실제 DB 재실행 금지.
-- 변경 이력 및 격리된 합성 데이터 테스트 전용.
-- 개인 DB 전용. 신규 설치에서는 실행하지 않는다. 012 적용 후 최초 1회만 실행한다.
-- 재실행 금지: 이후 사용자가 다시 표시한 여행을 숨길 수 있다.
-- 백업과 사전 점검 C를 마친 뒤 같은 세션에서 단계별로 실행한다. 일괄 실행 금지.

-- 1. 트랜잭션을 시작한다. 아래 조회 결과가 대상 DB의
-- ID 1, 인생, 삭제 상태 0, 표시 Y 한 건이 아니면 ROLLBACK 후 중단한다.
START TRANSACTION;
SELECT DATABASE() AS target_schema, trip_id, trip_name, is_deleted, calendar_visible_yn
FROM trip_list WHERE trip_id = 1 FOR UPDATE;

-- 2. 확인 후 UPDATE와 바로 다음 SELECT를 함께 실행한다.
UPDATE trip_list SET calendar_visible_yn = 'N'
WHERE trip_id = 1 AND is_deleted = 0 AND TRIM(trip_name) = '인생'
  AND calendar_visible_yn = 'Y';
SELECT ROW_COUNT() AS affected_rows;

-- 3. affected_rows = 1이고 아래 결과가 N이면 COMMIT; 그 외에는 ROLLBACK;
SELECT trip_id, calendar_visible_yn FROM trip_list WHERE trip_id = 1;
