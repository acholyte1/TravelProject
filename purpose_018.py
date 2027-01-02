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
        # Observation and candidate detection are intentionally independent.
        # A missing end is a possible ongoing residence, not known visits
        # in every intervening year. Do not generate an unbounded year range.
        comparison = observed
        if start and end:
            candidate_period = (start, end)
        elif start:
            candidate_period = (start, None)
        elif end:
            candidate_period = (low, end)
        else:
            candidate_period = (low, None)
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
        candidate_period = comparison or (begin, finish)
    years = tuple(range(observed[0].year, observed[1].year + 1)) if observed else ()
    return dict(row, start=start, end=end, years=years, visit_date=actual,
                first_bounds=(low, high), inferred_year=inferred,
                comparison=comparison, candidate_period=candidate_period,
                observed_period=observed, contradictory=contradiction)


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


def periods_may_overlap(left, right):
    """Unknown endpoints are unbounded for candidate detection only."""
    a,b=left
    c,d=right
    return not ((b is not None and c is not None and b<c) or
                (d is not None and a is not None and d<a))


def intersect_years(life, ordinary):
    """A confirmed pair may merge only years observed on BOTH endpoints.

    When either end is unknown, a possible overlap (and explicit user
    confirmation) is enough within a common observed year. Possible bounds
    never create new yearly visit evidence. Proven-disjoint pairs are rejected.
    """
    common=set(life["years"]) & set(ordinary["years"])
    a,b=life["candidate_period"],ordinary["candidate_period"]
    if not periods_may_overlap(a,b):
        return frozenset()
    return frozenset(y for y in common if periods_may_overlap(a,(date(y,1,1),date(y,12,31)))
                     and periods_may_overlap(b,(date(y,1,1),date(y,12,31))))


def review_candidates(kind, rows, decisions):
    """B/C priority is candidate detection, not a deletion instruction.

    Missing LIFE endpoints are possible bounds. Proven-disjoint stored
    duplicate decisions become stale/unreviewed, never suppress history.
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
                if state is not None and state not in REVIEW_STATES:
                    raise ValueError(f"Unknown review state: {state}")
                pa,pb=a["candidate_period"],b["candidate_period"]
                possible=periods_may_overlap(pa,pb)
                if state is None and not possible:
                    continue
                # C means known containment of recorded comparison intervals.
                # An open interval can still be C if one recorded day lies within the other.
                oa,ob=a["comparison"],b["comparison"]
                contained=bool(oa and ob and (oa[0]<=ob[0]<=ob[1]<=oa[1] or ob[0]<=oa[0]<=oa[1]<=ob[1]))
                stale=state==DUPLICATE and not possible
                if stale:
                    state=UNREVIEWED
                years=intersect_years(a,b) if possible else frozenset()
                # A one-day observed LIFE with missing end must not create
                # years for later general visits; the review resolves candidate
                # ambiguity but never invents evidence.
                result.append(dict(kind=kind,life_id=a["visit_id"],ordinary_id=b["visit_id"],
                                   id=a["id"],country_id=a["country_id"],life_trip_id=a["trip_id"],
                                   ordinary_trip_id=b["trip_id"],priority="C" if contained else "B" if possible else "D",
                                   state=state or UNREVIEWED,life_period=pa,ordinary_period=pb,
                                   duplicate_years=tuple(sorted(years)),stale=stale,can_duplicate=possible))
    return sorted(result,key=lambda r:(r["state"]!=UNREVIEWED,r["priority"]!="C",r["id"],r["life_id"],r["ordinary_id"]))


def duplicate_ids(candidates):
    """Index confirmed links by LIFE ID, ordinary ID and common observed years.

    Keep the ordinary endpoint: a globally confirmed relationship remains
    confirmed under any filter, but it suppresses LIFE only when the ordinary
    representative is actually available in that scope and year.
    """
    links=defaultdict(dict)
    for row in candidates:
        if row["state"]==DUPLICATE:
            links[row["life_id"]][row["ordinary_id"]]=frozenset(row["duplicate_years"])
    return dict(links)


def visit_events(rows, suppressed, year=None, *, country=False):
    """Canonical per-destination identities; source and first dates untouched.

    Country events are one per trip, including LIFE and mixed city purposes.
    City LIFE events retain the established recorded-date granularity.
    Resolve confirmed per-row suppression before deduplicating surviving
    country evidence; supplemental city years never form a second trip.
    """
    present=defaultdict(set)
    for row in rows:
        if row["purpose"] in TRAVEL:
            present[row["visit_id"]].update(row["years"])
        # A dated country row can represent a city arrival in the same
        # trip/country/year without creating a second country arrival event.
        for alias,years in row.get("represented_visits",{}).items():
            present[alias].update(years)
    events=set()
    for row in rows:
        if row["purpose"] not in ACTUAL:
            continue
        if year is not None and year not in row["years"]:
            continue
        if row["purpose"]=="LIFE":
            years=set(row["years"])
            if year is not None:
                years &= {year}
            covered={y for ordinary_id, common in suppressed.get(row["visit_id"],{}).items()
                     for y in common & present[ordinary_id]}
            if row["visit_date"] and years-covered:
                events.add(("TRIP",row["trip_id"]) if country else ("LIFE",row["visit_date"]))
        else:
            events.add(("TRIP",row["trip_id"]))
    return events


def valid_visit_statuses():
    return {"TRIP","WORK","LIFE","PICK"}
