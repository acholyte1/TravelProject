def begin_018_write(cursor):
    # Per-destination review locks are acquired after the visit-period check.
    # READ COMMITTED lets review evaluation see earlier committed same-target
    # writes after acquiring that lock, instead of an old RR snapshot.
    cursor.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")


def lock_018_destinations(cursor,kind,ids):
    if kind not in ("country","location"):
        raise ValueError("Invalid review kind")
    for ident in sorted(set(ids)):
        cursor.execute(f"SELECT {kind}_id FROM {kind}_list WHERE {kind}_id=%s FOR UPDATE",(ident,))
        cursor.fetchall()


def lock_018_trip_destinations(cursor,trip_id):
    # Consistent order: countries then locations, IDs ascending.
    for kind in ("country","location"):
        cursor.execute(f"SELECT DISTINCT {kind}_id AS target FROM trip_{kind}_list WHERE trip_id=%s",(trip_id,))
        lock_018_destinations(cursor,kind,[r["target"] for r in cursor.fetchall()])
