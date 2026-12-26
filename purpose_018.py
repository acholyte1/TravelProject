"""018 shared purpose, date, and duplicate policies (no database dependency)."""
import json
from collections import defaultdict
from datetime import date
from functools import lru_cache
from pathlib import Path

PURPOSE_LABELS = {"TRIP": "여행", "WORK": "출장", "LIFE": "일상·무기한", "PICK": "방문 희망"}
PRIORITY = {"PICK": 1, "TRIP": 2, "WORK": 3, "LIFE": 4}
ACTUAL = frozenset({"TRIP", "WORK", "LIFE"})
TRAVEL = frozenset({"TRIP", "WORK"})
DUPLICATE = "confirmed_duplicate"
INDEPENDENT = "confirmed_independent"
UNREVIEWED = "unreviewed"
REVIEW_STATES = frozenset({DUPLICATE, INDEPENDENT, UNREVIEWED})


def purpose(value, *, nullable=False):
    if nullable and (value is None or value == ""):
        return None
    if value not in PURPOSE_LABELS:
        raise ValueError("올바른 여행 목적을 선택해 주세요.")
    return value


def effective_purpose(trip_type, override=None, parent_override=None):
    return purpose(override, nullable=True) or purpose(parent_override, nullable=True) or purpose(trip_type)


def rollup(values, pick=False):
    return max((*values, *(["PICK"] if pick else [])), key=PRIORITY.__getitem__, default=None)


@lru_cache(maxsize=1)
def map_catalogue():
    path = Path(__file__).resolve().parent / "static/maps/world-50m-keys.json"
    return {row["code"]: row for row in json.loads(path.read_text(encoding="utf-8"))["items"]}


def map_code(value):
    if value in (None, ""):
        return None
    if value not in map_catalogue():
        raise ValueError("제공된 지도 키 목록의 식별 코드를 입력해 주세요.")
    return value


def safe_date(value):
    return None if value == date.max else value


def normalize_visit(row, trip):
    """Use recorded dates, never synthesize a reversed interval (AC-02).

    Keep raw storage and provenance separate. LIFE never inherits an observed
    year from the parent trip. A contradictory inferred endpoint is clamped to
    the actual known date instead of creating a reversed comparison interval.
    """
    row = dict(row)
    start, end = safe_date(row.get("start")), safe_date(row.get("end"))
    trip_start, trip_end = safe_date(trip.get("start")), safe_date(trip.get("end"))
    actual = start or end
    inferred = False
    contradiction = False
    kind = row["purpose"]
    if start and end and start > end:
        # Legacy contradictory explicit dates: preserve the original but use
        # the verified start as a single day for read-only aggregation.
        end = start
        contradiction = True
    if kind == "LIFE":
        low = start or trip_start
        high = actual
        if low and high and low > high:
            low = high
            contradiction = True
        observed = (actual, end or actual) if actual else None
        comparison = observed
    else:
        # Ordinary trip date boundaries can clarify a missing visit endpoint,
        # but only observed dates may force a contradictory period to clamp.
        begin = start or trip_start or end
        finish = end or trip_end or start
        if begin and finish and begin > finish:
            contradiction = True
            if actual:
                begin = finish = actual
            else:
                begin = finish = None
        if start:
            low = high = start
            observed = (start, end or start)
        else:
            low, high = trip_start, end or trip_end
            if low and high and low > high:
                low = high = end if end else None
                contradiction = True
            if trip_end and end and end > trip_end:
                low = high = end
                contradiction = True
            inferred = bool(low and high and low.year == high.year)
            observed = (low, low) if inferred else None
        comparison = (begin, finish) if begin and finish else None
    years = tuple(range(observed[0].year, observed[1].year + 1)) if observed else ()
    return dict(row, start=start, end=end, years=years, visit_date=actual,
                first_bounds=(low, high), inferred_year=inferred,
                comparison=comparison, contradictory=contradiction)


def first_groups(rows):
    """Earliest possible arrival range is [min(lower), min(upper)]."""
    groups = defaultdict(list)
    for row in rows:
        groups[row["id"]].append(row)
    result = {}
    for ident, visits in groups.items():
        upper = min((r["first_bounds"][1] for r in visits if r["first_bounds"][1] is not None), default=None)
        possible = [r for r in visits if upper is None or r["first_bounds"][0] is None or r["first_bounds"][0] <= upper]
        lows = [r["first_bounds"][0] for r in possible]
        lower = min(lows) if lows and all(lo is not None for lo in lows) else None
        year = lower.year if lower and upper and lower <= upper and lower.year == upper.year else None
        exact = bool(lower and upper and lower == upper and all(r["first_bounds"] == (lower, upper) for r in possible))
        result[ident] = (year, {r["visit_id"] for r in possible}, exact)
    return result


def classify_parent(city, parents):
    """Explicit trip/country match; date containment only to resolve multiple choices."""
    candidates = [p for p in parents if p["trip_id"] == city["trip_id"] and p["country_id"] == city["country_id"]]
    if len(candidates) == 1:
        return candidates[0]["visit_id"], "unique"
    if not candidates:
        return None, "unmatched"
    start, end = safe_date(city.get("start")), safe_date(city.get("end"))
    if start is None or end is None or start > end:
        return None, "ambiguous"
    containing = [p for p in candidates if safe_date(p.get("start")) and safe_date(p.get("end"))
                  and safe_date(p["start"]) <= start <= end <= safe_date(p["end"])]
    if len(containing) == 1:
        return containing[0]["visit_id"], "contained"
    return None, "ambiguous" if len(containing) > 1 else "unmatched"


def review_key(kind, life_id, ordinary_id):
    return kind, life_id, ordinary_id


def review_candidates(kind, rows, decisions):
    """Detect B/C only. Explicit confirmed decisions also survive date changes.

    A pair of same-destination visits is still a candidate if recorded dates
    partially overlap. Complete containment is a priority, not a decision.
    """
    groups = defaultdict(list)
    for row in rows:
        groups[(row["id"], row["country_id"])].append(row)
    result = []
    for visits in groups.values():
        life = [v for v in visits if v["purpose"] == "LIFE"]
        ordinary = [v for v in visits if v["purpose"] in TRAVEL]
        for a in life:
            for b in ordinary:
                if a["trip_id"] == b["trip_id"]:
                    continue
                key = review_key(kind, a["visit_id"], b["visit_id"])
                state = decisions.get(key)
                pa, pb = a["comparison"], b["comparison"]
                overlap = bool(pa and pb and max(pa[0], pb[0]) <= min(pa[1], pb[1]))
                contained = bool(overlap and (pa[0] <= pb[0] <= pb[1] <= pa[1]
                                              or pb[0] <= pa[0] <= pa[1] <= pb[1]))
                if state is None and not overlap:
                    continue
                if state is not None and state not in REVIEW_STATES:
                    raise ValueError(f"Unknown review state: {state}")
                result.append(dict(kind=kind, life_id=a["visit_id"], ordinary_id=b["visit_id"],
                                   id=a["id"], country_id=a["country_id"], life_trip_id=a["trip_id"],
                                   ordinary_trip_id=b["trip_id"], priority="C" if contained else "B" if overlap else "D",
                                   state=state or UNREVIEWED, life_period=pa, ordinary_period=pb))
    return sorted(result, key=lambda r: (r["state"] != UNREVIEWED, r["priority"] != "C", r["id"], r["life_id"], r["ordinary_id"]))


def duplicate_ids(candidates):
    """Confirmed LIFE duplicates suppress that LIFE visit throughout history.

    Multiple ordinary trip IDs remain distinct, even when a broad LIFE row is
    linked to each. Filtering must never resurrect a suppressed LIFE event.
    """
    return {row["life_id"] for row in candidates if row["state"] == DUPLICATE}


def visit_events(rows, suppressed, year=None):
    """Canonical valid visit-event identities for one destination."""
    events = set()
    for row in rows:
        if row["purpose"] not in ACTUAL or row["visit_id"] in suppressed:
            continue
        if year is not None and year not in row["years"]:
            continue
        if row["purpose"] == "LIFE":
            if row["visit_date"]:
                events.add(("LIFE", row["visit_date"]))
        else:
            events.add(("TRIP", row["trip_id"]))
    return events
