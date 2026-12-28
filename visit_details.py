"""Per-visit notes and ordered links. Call writers under the trip row lock."""
import hashlib
import ipaddress
import json
import re
from datetime import date
from urllib.parse import urlsplit


def valid_url(value):
    if not 1 <= len(value) <= 2048 or re.search(r'[\s\x00-\x1f\x7f\\<>"\ud800-\udfff]', value):
        return False
    try:
        parts = urlsplit(value)
        if (parts.scheme not in ("http", "https") or not parts.hostname or
                parts.username is not None or parts.netloc.endswith(":") or parts.port == 0):
            return False
        host = parts.hostname.encode("idna").decode("ascii").removesuffix(".")
        if "[" in parts.netloc:
            return ("%" not in host and ipaddress.IPv6Address(host) and
                    bool(re.fullmatch(r"\[[^\]]+\](?::[0-9]+)?", parts.netloc)))
        labels = host.split(".")
        if re.fullmatch(r"(?:[0-9]+|0x[0-9a-f]*)", labels[-1], re.I):
            return bool(ipaddress.IPv4Address(host))
        return len(host) <= 253 and all(
            re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", label)
            for label in labels)
    except ValueError:
        return False


def parse_details(form, existing, start, end):
    def retained_date(day):
        if day and start and end and start.isoformat() <= day <= end.isoformat():
            return day
        return None

    if any(len(form.getlist(field)) > 1 for field in ("memo", "urls")):
        raise ValueError("메모와 링크 목록은 한 번만 전달해 주세요.")
    memo = form.get("memo", "").replace("\r\n", "\n").replace("\r", "\n").strip() or None
    if memo and "\x00" in memo:
        raise ValueError("메모에 NULL 문자(U+0000)를 사용할 수 없습니다.")
    if memo and len(memo.encode()) > 65535:
        raise ValueError("메모는 UTF-8 기준 65,535바이트 이내로 입력해 주세요.")
    if "urls" not in form:
        # Older date-only forms must preserve link identity and ordering.
        adjusted = [dict(r, visit_date=retained_date(r["visit_date"])) for r in existing]
        return memo, adjusted if adjusted != existing else None
    try:
        rows = json.loads(form["urls"])
    except (ValueError, RecursionError):
        rows = None
    if not isinstance(rows, list):
        raise ValueError("링크 목록 형식이 올바르지 않습니다.")
    allowed = {row["id"]: row["visit_date"] for row in existing}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("링크 형식이 올바르지 않습니다.")
        key = row.get("id")
        previous_day = None
        if key is not None:
            if type(key) is not int or key not in allowed:
                raise ValueError("이 방문에 속한 링크를 한 번씩만 지정해 주세요.")
            previous_day = allowed.pop(key)
        if "visit_date" not in row:
            row["visit_date"] = retained_date(previous_day)
        elif row["visit_date"] in (None, ""):
            row["visit_date"] = None
        else:
            day = row["visit_date"]
            try:
                if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day or not retained_date(day):
                    raise ValueError
            except ValueError:
                raise ValueError("링크 날짜는 방문 기간 안의 유효한 날짜를 선택해 주세요.") from None
        row.pop("sort_order", None)
        validate_link(row)
    return memo, rows


def validate_link(row):
    title = row.get("title", "")
    if title is None:
        title = ""
    if not isinstance(title, str) or len(title.strip()) > 150 or re.search(r"[\ud800-\udfff]", title):
        raise ValueError("링크 제목은 150자 이내로 입력해 주세요.")
    if "\x00" in title:
        raise ValueError("링크 제목에 NULL 문자(U+0000)를 사용할 수 없습니다.")
    row["title"] = title.strip() or None
    if not isinstance(row.get("url"), str) or not valid_url(row["url"].strip()):
        raise ValueError("유효한 HTTP 또는 HTTPS 주소를 2,048자 이내로 입력해 주세요.")
    row["url"] = row["url"].strip()
    if row.setdefault("platform", "other") not in ("blog", "instagram", "youtube", "map", "other"):
        raise ValueError("링크 플랫폼이 올바르지 않습니다.")


def load_details(cursor, trip_id, visits, visit_id=None, country_id=None):
    if not visits:
        return
    by_id = {v["trip_location_id"]: v for v in visits}
    for visit in visits:
        visit["urls"] = []
    conditions = ["v.trip_id = %s"]
    params = [trip_id]
    if visit_id is not None:
        conditions.append("u.trip_location_id = %s")
        params.append(visit_id)
    if country_id is not None:
        conditions.append("v.country_id = %s")
        params.append(country_id)
    cursor.execute(
        """SELECT u.trip_location_id, u.trip_location_url_id AS id, u.title, u.url,
                  u.platform, u.visit_date, u.sort_order, u.created_at, u.updated_at
           FROM trip_location_url u JOIN trip_location_list v USING (trip_location_id)
           WHERE """ + " AND ".join(conditions) +
        " ORDER BY u.trip_location_id, u.visit_date IS NULL, u.visit_date, u.sort_order, u.trip_location_url_id", tuple(params),
    )
    for row in cursor.fetchall():
        if isinstance(row["visit_date"], date):
            row["visit_date"] = row["visit_date"].isoformat()
        by_id[row["trip_location_id"]]["urls"].append(row)
    for visit in visits:
        snapshot = [visit.get(k) for k in ("trip_location_id", "location_id", "location_in",
                                            "location_out", "sort_order", "memo", "urls")]
        visit["version"] = digest(snapshot)


def digest(value):
    return hashlib.sha256(json.dumps(value, default=str, sort_keys=True).encode()).hexdigest()


def save_urls(cursor, visit_id, existing, rows):
    if rows is None:
        return
    previous = {row["id"]: row for row in existing}
    for index, row in enumerate(rows):
        values = (row["title"], row["url"], row["platform"], row["visit_date"], row.get("sort_order", index))
        if row.get("id") is None:
            cursor.execute(
                """INSERT INTO trip_location_url (title, url, platform, visit_date, sort_order, trip_location_id)
                   VALUES (%s, %s, %s, %s, %s, %s)""", (*values, visit_id))
        else:
            old = previous.pop(row["id"])
            if values != (old["title"], old["url"], old["platform"], old["visit_date"], old["sort_order"]):
                cursor.execute(
                    """UPDATE trip_location_url SET title=%s, url=%s, platform=%s, visit_date=%s, sort_order=%s
                       WHERE trip_location_id=%s AND trip_location_url_id=%s""",
                    (*values, visit_id, row["id"]))
    for key in previous:
        cursor.execute("DELETE FROM trip_location_url WHERE trip_location_id=%s AND trip_location_url_id=%s",
                       (visit_id, key))
