"""Read-only dashboard aggregation. No schema changes or inferred trip purposes."""
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

DURATION_LABELS = ("당일", "1~3일", "4~7일", "8~14일", "15일 이상")
YEAR_METRICS = (
    ("count", "출발 여행 수", "회"),
    ("days", "여행 일수", "일"),
    ("countries", "방문 국가 수", "개"),
    ("cities", "방문 도시 수", "개"),
    ("new_countries", "최초 방문 국가 수", "개"),
    ("new_cities", "최초 방문 도시 수", "개"),
)


def valid_range(row):
    start, end = row.get("start"), row.get("end")
    return start is not None and end is not None and start <= end


def overlap_year(row, year):
    return valid_range(row) and row["start"].year <= year <= row["end"].year


def date_years(row):
    if not valid_range(row):
        return (row["start"].year,) if row.get("start") is not None else ()
    return range(row["start"].year, row["end"].year + 1)


def days_in_year(row, year):
    if not overlap_year(row, year):
        return 0
    start = max(row["start"], date(year, 1, 1))
    end = min(row["end"], date(year + 1, 1, 1)) if year < 9999 else row["end"]
    return max(0, (end - start).days)


def duration(row):
    return (row["end"] - row["start"]).days


def percent(n, d):
    return float((Decimal(100) * n / d).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)) if d else None


def mean(values):
    return sum(map(Decimal, values), Decimal(0)) / len(values) if values else None


def highlight(trips, cv, lv):
    dated = sorted((t for t in trips if t["start"] is not None), key=lambda t: (t["start"], t["id"]))
    complete = sorted((t for t in trips if valid_range(t)), key=lambda t: (t["start"], t["id"]))
    counts = []
    for rows in (cv, lv):
        pairs = defaultdict(set)
        for row in rows:
            pairs[row["trip_id"]].add(row["id"])
        counts.append({key: len(value) for key, value in pairs.items()})
    def largest(mapping):
        found = [t for t in trips if mapping.get(t["id"], 0)]
        return max(found, key=lambda t: (mapping[t["id"]], -t["id"]), default=None)
    first = dated[0] if dated else None
    last = dated[-1] if dated else None
    longest = max(complete, key=lambda t: (duration(t), -t["id"]), default=None)
    shortest = min(complete, key=lambda t: (duration(t), t["id"]), default=None)
    country = largest(counts[0])
    city = largest(counts[1])
    gap = 0
    before = after = None
    # A known departure or return establishes at least that travel day, not
    # a duration. Keep these intervals separate from the departure highlights.
    intervals = []
    for t in trips:
        if valid_range(t):
            intervals.append((t["start"], t["end"], t))
        elif known := t["start"] or t["end"]:
            intervals.append((known, known, t))
    intervals.sort(key=lambda item: (item[0], item[2]["id"]))
    if intervals:
        _, frontier_end, frontier = intervals[0]
        for start, end, t in intervals[1:]:
            missing = max(0, (start - frontier_end).days - 1)
            if missing > gap:
                gap, before, after = missing, frontier, t
            if end > frontier_end:
                frontier, frontier_end = t, end
    items = []
    for label, t, value in [
        ("최초 여행 기록", first, str(first["start"]) if first else ""),
        ("최근 여행 기록", last, str(last["start"]) if last else ""),
        ("최장 기간 여행", longest, f"{duration(longest)}일" if longest else ""),
        ("최단 기간 여행", shortest, f"{duration(shortest)}일" if shortest else ""),
        ("최다 국가 방문", country, f"{counts[0][country['id']]}개국" if country else ""),
        ("최다 도시 방문", city, f"{counts[1][city['id']]}개 도시" if city else ""),
    ]:
        items.append({"label": label, "trip": t, "value": value})
    return items, {"days": gap, "before": before, "after": after} if before else None
