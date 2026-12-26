"""Explicit offline migration/rehearsal runner. No default database target.

Usage: python -m scripts.migrate_018 --database RESTORED_SCHEMA prepare --life-id 123
A verified backup and stopped writers are prerequisites; main/personal data
must not be migrated during independent review.
"""
import argparse
import json
from pathlib import Path


def gate(conn, *, legacy_ack=()):
    import pymysql
    from dashboard_018 import load_dashboard
    from review_018 import prepare_reviews
    from purpose_018 import UNREVIEWED
    from scripts.migrate_018_expand import _fk
    block, warn = [], []
    with conn.cursor() as cur:
        if not _fk(cur):
            block.append("Missing composite city FK")
        cur.execute("SELECT COUNT(*) FROM trip_list WHERE trip_type IS NULL OR in_date='9999-12-31' OR out_date='9999-12-31'")
        if cur.fetchone()[0]:
            block.append("Unconverted/sentinel trip dates")
        cur.execute("""SELECT COUNT(*) FROM trip_location_list l LEFT JOIN trip_country_list c
                      ON c.trip_country_id=l.trip_country_id AND c.trip_id=l.trip_id AND c.country_id=l.country_id
                      WHERE l.trip_country_id IS NOT NULL AND c.trip_country_id IS NULL""")
        if cur.fetchone()[0]:
            block.append("Mismatching country linkage")
        cur.execute("""SELECT l.trip_location_id,l.trip_id,l.country_id,
                       COALESCE(l.visit_purpose,t.trip_type) AS fallback_purpose,
                       SUM(c.visit_purpose IS NOT NULL AND c.visit_purpose<>COALESCE(l.visit_purpose,t.trip_type)) AS differing
                       FROM trip_location_list l JOIN trip_list t USING(trip_id)
                       LEFT JOIN trip_country_list c ON c.trip_id=l.trip_id AND c.country_id=l.country_id
                       WHERE l.trip_country_id IS NULL GROUP BY l.trip_location_id,l.trip_id,l.country_id,fallback_purpose""")
        for visit,tid,country,_,different in cur.fetchall():
            row=dict(visit_id=visit,trip_id=tid,country_id=country)
            if different:
                block.append({"ambiguous_purpose":row})
            else:
                warn.append({"unlinked_city":row})
    # Physical legacy flags are read ONLY for migration discrepancy audit,
    # never as a second operational status. A change from infinity to finite
    # must be explicitly reviewed rather than silently discarded.
    legacy_ack=set(legacy_ack)
    with conn.cursor() as cur:
        for kind in ("country","location"):
            cur.execute("""SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()
                           AND TABLE_NAME=%s AND COLUMN_NAME='unlimited_visit_yn'""",(f"{kind}_list",))
            if not cur.fetchone()[0]:
                continue
            cur.execute(f"""SELECT m.{kind}_id,s.actual_visit_count,s.representative_status
                            FROM {kind}_list m JOIN {kind}_visit_summary_view s USING({kind}_id)
                            WHERE m.unlimited_visit_yn='Y' AND NOT (s.representative_status <=> 'LIFE')""")
            for ident,count,status in cur.fetchall():
                key=f"{kind}:{ident}"
                item={"legacy_unlimited_without_life":dict(key=key,actual_visit_count=count,representative_status=status)}
                if key in legacy_ack:
                    item["acknowledged"]=True
                    warn.append(item)
                else:
                    block.append(item)
    with conn.cursor(pymysql.cursors.DictCursor) as cur:
        _,_,candidates=prepare_reviews(load_dashboard(cur))
        # Conservative deployment gate; every detected unreviewed overlap can
        # change a future filtered revisit count. Never silently downgrade it.
        block.extend({"unreviewed":row} for row in candidates if row["state"]==UNREVIEWED)
    return dict(block=block,warn=warn,cutover_allowed=not block)


def contract(conn, *, legacy_ack=()):
    """Separate phase, only after full independent test/dependency verification."""
    result=gate(conn,legacy_ack=legacy_ack)
    if not result["cutover_allowed"]:
        raise RuntimeError("Unresolved 018 migration gate")
    with conn.cursor() as cur:
        for kind in ("country","location"):
            table=f"{kind}_list"
            # A derived compatibility alias in a view is valid. A reference to
            # the physical master column is not; inspect old/custom views too.
            cur.execute("""SELECT TABLE_NAME,VIEW_DEFINITION FROM information_schema.VIEWS
                           WHERE TABLE_SCHEMA=DATABASE()""")
            for view,definition in cur.fetchall():
                if "unlimited_visit_yn" in definition.lower() and view not in ("country_visit_count_view","location_visit_count_view"):
                    raise RuntimeError(f"Unexpected unlimited flag view dependency: {view}")
            cur.execute("""SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()
                           AND TABLE_NAME=%s AND COLUMN_NAME='unlimited_visit_yn'""",(table,))
            if not cur.fetchone()[0]:
                continue
            check=f"chk_{kind}_unlimited_visit_count"
            cur.execute("""SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS
                           WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND CONSTRAINT_NAME=%s""",(table,check))
            if cur.fetchone()[0]:
                cur.execute(f"ALTER TABLE {table} DROP CHECK {check}")
            cur.execute(f"ALTER TABLE {table} DROP COLUMN unlimited_visit_yn")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database",required=True,help="Explicit, approved restored DB schema")
    parser.add_argument("--backup",type=Path,help="Path to verified external backup dump (required for writes)")
    parser.add_argument("--offline-confirmed",action="store_true",help="All writers stopped and backup restore verified")
    parser.add_argument("--ack-legacy-unlimited",action="append",default=[],metavar="KIND:ID",
                        help="Explicit operator-approved audit discrepancy (country:ID or location:ID); repeat per row")
    sub=parser.add_subparsers(dest="phase",required=True)
    prepare=sub.add_parser("prepare",help="Expand, migrate, backfill, review tables and views on restored DB")
    prepare.add_argument("--life-id",type=int,action="append",required=True)
    prepare.add_argument("--work-id",type=int,action="append",default=[])
    sub.add_parser("gate")
    finish=sub.add_parser("contract")
    finish.add_argument("--independent-verification-passed",action="store_true",required=True)
    args=parser.parse_args()
    import re
    if any(not re.fullmatch(r"(country|location):[1-9][0-9]*",key) for key in args.ack_legacy_unlimited):
        parser.error("Invalid legacy unlimited acknowledgement; use country:ID or location:ID")
    if args.phase!="gate" and (not args.offline_confirmed or not args.backup or not args.backup.is_file() or not args.backup.stat().st_size):
        parser.error("Writes require an existing verified backup and explicit offline confirmation")
    from config import DB_HOST,DB_USER,DB_PASSWORD
    import pymysql
    from scripts.migrate_018_expand import apply_expand, create_review_tables
    from scripts.migrate_018_data import migrate_data, backfill_city_parents, create_views
    with pymysql.connect(host=DB_HOST,user=DB_USER,password=DB_PASSWORD,database=args.database) as conn:
        if args.phase=="prepare":
            with conn.cursor() as cur: apply_expand(cur)
            report=migrate_data(conn,life_trip_ids=args.life_id,work_trip_ids=args.work_id)
            parents=backfill_city_parents(conn)
            with conn.cursor() as cur:
                create_review_tables(cur)
                create_views(cur)
            result=dict(data=report,parents=parents,**gate(conn,legacy_ack=args.ack_legacy_unlimited))
        elif args.phase=="gate":
            result=gate(conn,legacy_ack=args.ack_legacy_unlimited)
        else:
            result=contract(conn,legacy_ack=args.ack_legacy_unlimited)
        print(json.dumps(result,ensure_ascii=False,default=str,indent=2))
        return 0 if result["cutover_allowed"] else 2


if __name__=="__main__":
    raise SystemExit(main())
