"""Trip-level links. Writers lock the active trip before reading the collection."""
import json

from visit_details import validate_link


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
