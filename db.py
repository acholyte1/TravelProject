import os
import pymysql
from config import *


class MigratedDatabaseError(pymysql.OperationalError):
    """Fail closed instead of running 017 against a converted database."""


def get_connection():
    conn = pymysql.connect(
        host=DB_HOST,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME
    )
    try:
        # Check the additive schema marker, including interrupted prepare.
        # Explicit mode is required; OFF alone is not a database rollback.
        if not (os.getenv("TRAVEL_018_ENABLED") == "1" or os.getenv("TRAVEL_018_REVIEW_ONLY") == "1"):
            with conn.cursor() as cur:
                cur.execute("""SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE()
                               AND TABLE_NAME='migration_018_state'""")
                marked=bool(cur.fetchone()[0])
                cur.execute("""SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()
                               AND TABLE_NAME='trip_list' AND COLUMN_NAME='trip_type'""")
                if marked or cur.fetchone()[0]:
                    raise MigratedDatabaseError(1644,"018 준비 DB에 017 모드를 사용할 수 없습니다. 검토 전용 모드 또는 백업 복원이 필요합니다.")
            # Do not give callers a preexisting consistent snapshot.
            conn.rollback()
        return conn
    except BaseException:
        conn.close()
        raise
