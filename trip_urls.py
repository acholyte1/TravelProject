"""Trip-level links. Writers lock the active trip before reading the collection."""
import json

from visit_details import digest, validate_link


def load_trip_urls(cursor, trip_id):
    cursor.execute(
        """SELECT trip_url_id AS id, title, url, platform, sort_order, created_at, updated_at
           FROM trip_url WHERE trip_id=%s ORDER BY sort_order, trip_url_id""", (trip_id,))
    rows = list(cursor.fetchall())
    return rows, digest([trip_id, rows])


def parse_trip_urls(raw, existing):
    try:
        rows = json.loads(raw)
    except (ValueError, RecursionError):
        rows = None
    if not isinstance(rows, list):
        raise ValueError("링크 목록 형식이 올바르지 않습니다.")
    allowed = {item["id"] for item in existing}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("링크 형식이 올바르지 않습니다.")
        key = row.get("id")
        if key is not None:
            if type(key) is not int or key not in allowed:
                raise ValueError("이 여행에 속한 링크를 한 번씩만 지정해 주세요.")
            allowed.remove(key)
        validate_link(row)
    return rows


def save_trip_urls(cursor, trip_id, existing, rows):
    previous = {item["id"]: item for item in existing}
    for index, row in enumerate(rows):
        values = (row["title"], row["url"], row["platform"], index)
        key = row.get("id")
        if key is None:
            cursor.execute(
                "INSERT INTO trip_url(title,url,platform,sort_order,trip_id) VALUES(%s,%s,%s,%s,%s)",
                (*values, trip_id))
        else:
            old = previous.pop(key)
            if values != (old["title"], old["url"], old["platform"], old["sort_order"]):
                cursor.execute(
                    """UPDATE trip_url SET title=%s, url=%s, platform=%s, sort_order=%s
                       WHERE trip_id=%s AND trip_url_id=%s""", (*values, trip_id, key))
    for key in previous:
        cursor.execute("DELETE FROM trip_url WHERE trip_id=%s AND trip_url_id=%s", (trip_id, key))
