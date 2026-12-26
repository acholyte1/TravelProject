"""018 cutover data phase, called explicitly by an approved offline migration.

Run on a restored disposable DB first. The operator supplies explicit trip IDs
for LIFE and WORK; no inference from names or country status. DDL commits
implicitly, so use the verified full backup for rollback, not a partial ALTER
rollback. No automatic connection is opened by this module.
"""
from collections import Counter
from pathlib import Path

from purpose_018 import classify_parent

ROOT = Path(__file__).resolve().parents[1]


def prepare_legacy_status(cursor):
    """Expand the legacy master enum without changing rows (idempotent)."""
    expanded = "enum('TRIP','STAY','WANT','WORK','LIFE','PICK')"
    final = "enum('TRIP','WORK','LIFE','PICK')"
    for table in ("country_list", "location_list"):
        cursor.execute("""SELECT COLUMN_TYPE FROM information_schema.COLUMNS
                          WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND COLUMN_NAME='visit_status'""", (table,))
        row = cursor.fetchone()
        if not row or row[0] not in {"enum('TRIP','STAY','WANT')", expanded, final}:
            raise RuntimeError(f"Unexpected legacy status schema: {table}: {row!r}")
        if row[0] not in (expanded, final):
            cursor.execute(f"ALTER TABLE {table} MODIFY COLUMN visit_status {expanded} NULL")
    cursor.execute("""CREATE TABLE IF NOT EXISTS migration_018_state (
        stage VARCHAR(32) NOT NULL PRIMARY KEY,
        completed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB""")


def migrate_data(conn, *, life_trip_ids, work_trip_ids=()):
    """Normalize and classify existing rows once in a transaction.

    life_trip_ids must match all legacy sentinel trips exactly. Other known
    historical trips are TRIP unless explicitly selected as WORK. Old master
    STAY becomes WORK; WANT becomes PICK and sets pick_yn. Visit-specific
    purposes are never guessed from a destination's master status.
    """
    life, work = set(life_trip_ids), set(work_trip_ids)
    if life & work or any(not isinstance(i,int) or i <= 0 for i in life | work):
        raise ValueError("Explicit LIFE/WORK IDs must be positive and disjoint")
    with conn.cursor() as cur:
        prepare_legacy_status(cur)
    conn.begin()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT stage FROM migration_018_state WHERE stage='data' FOR UPDATE")
            if cur.fetchone():
                cur.execute("SELECT COUNT(*) FROM trip_list WHERE trip_type IS NULL OR out_date='9999-12-31'")
                if cur.fetchone()[0]:
                    raise RuntimeError("018 data stage marked complete but legacy trips remain")
                conn.commit()
                return {"already_applied": True}
            cur.execute("SELECT trip_id, out_date='9999-12-31', in_date='9999-12-31', trip_type FROM trip_list FOR UPDATE")
            records = cur.fetchall()
            all_ids = {r[0] for r in records}
            sentinels = {r[0] for r in records if r[1]}
            if sentinels != life or not work <= all_ids or any(r[2] for r in records):
                raise RuntimeError(f"Review legacy trip date/ID list first; sentinel IDs={sorted(sentinels)}")
            if any(r[3] is not None for r in records):
                raise RuntimeError("Trip types already populated without migration stage marker")
            for ident in sorted(all_ids):
                kind = "LIFE" if ident in life else "WORK" if ident in work else "TRIP"
                if kind == "LIFE":
                    cur.execute("UPDATE trip_list SET trip_type='LIFE',out_date=NULL,stayed_day=NULL WHERE trip_id=%s", (ident,))
                else:
                    cur.execute("UPDATE trip_list SET trip_type=%s WHERE trip_id=%s", (kind,ident))
            for table in ("country_list", "location_list"):
                cur.execute(f"UPDATE {table} SET pick_yn='Y' WHERE visit_status='WANT'")
                cur.execute(f"UPDATE {table} SET visit_status='WORK' WHERE visit_status='STAY'")
                cur.execute(f"UPDATE {table} SET visit_status='PICK' WHERE visit_status='WANT'")
            cur.execute("INSERT INTO migration_018_state(stage) VALUES('data')")
        conn.commit()
        return {"life":len(life), "work":len(work), "trip":len(all_ids-life-work)}
    except BaseException:
        conn.rollback()
        raise


def backfill_city_parents(conn):
    """Automatically link only unique candidates; return an explicit unresolved report.

    Includes every stored LIFE/deleted visit as well as ordinary visits. Already
    explicitly linked rows are kept unchanged; the composite FK verifies them.
    """
    import pymysql
    conn.begin()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute("""SELECT trip_country_id AS visit_id,trip_id,country_id,in_date AS `start`,out_date AS `end`
                           FROM trip_country_list ORDER BY trip_country_id FOR UPDATE""")
            parents = cur.fetchall()
            cur.execute("""SELECT trip_location_id AS visit_id,trip_id,country_id,location_id,
                               trip_country_id,location_in AS `start`,location_out AS `end`
                           FROM trip_location_list ORDER BY trip_location_id FOR UPDATE""")
            cities = cur.fetchall()
            counts, unresolved = Counter(), []
            for city in cities:
                if city["trip_country_id"] is not None:
                    counts["already_linked"] += 1
                    continue
                ident, reason = classify_parent(city, parents)
                counts[reason] += 1
                if ident is not None:
                    cur.execute("UPDATE trip_location_list SET trip_country_id=%s WHERE trip_location_id=%s AND trip_country_id IS NULL",
                                (ident,city["visit_id"]))
                else:
                    unresolved.append(dict(visit_id=city["visit_id"],trip_id=city["trip_id"],country_id=city["country_id"],reason=reason))
        conn.commit()
        return {"counts":dict(counts),"unresolved":unresolved}
    except BaseException:
        conn.rollback()
        raise


def create_views(cursor):
    """Create 018 summary views only after the offline classification phase."""
    sql = (ROOT / "migrations/018_summary_views.sql").read_text(encoding="utf-8")
    for stmt in "\n".join(line for line in sql.splitlines() if not line.startswith("--")).split(";"):
        if stmt.strip():
            cursor.execute(stmt)
