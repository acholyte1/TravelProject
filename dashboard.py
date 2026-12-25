"""Read-only dashboard aggregation. No schema changes or inferred trip purposes."""
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

STATUS_LABELS = {"TRIP": "여행", "STAY": "출장", "WANT": "방문 희망"}
DURATION_LABELS = ("당일", "1~3일", "4~7일", "8~14일", "15일 이상")
YEAR_METRICS = (
    ("count", "출발 여행 수", "회"),
    ("days", "여행 일수", "일"),
    ("countries", "방문 국가 수", "개"),
    ("cities", "방문 도시 수", "개"),
    ("new_countries", "최초 방문 국가 수", "개"),
    ("new_cities", "최초 방문 도시 수", "개"),
)


def load_dashboard(cursor):
    """Read base records, one row per entity/visit; never join URL rows directly."""
    queries = {
        "regions": "SELECT region_id AS id, region_name_ko AS name FROM region_list ORDER BY region_id",
        "countries": """
            SELECT country_id AS id, country_name AS en,
                   COALESCE(NULLIF(country_name_ko, ''), country_name) AS name,
                   region_id, visit_status AS status, unlimited_visit_yn AS unlimited
            FROM country_list
        """,
        "cities": """
            SELECT location_id AS id, country_id,
                   COALESCE(NULLIF(location_name_ko, ''), location_name) AS name,
                   visit_status AS status, unlimited_visit_yn AS unlimited
            FROM location_list
        """,
        "trips": """
            SELECT trip_id AS id, trip_name AS name, in_date AS `start`, out_date AS `end`,
                   calendar_visible_yn AS `visible`
            FROM trip_list WHERE is_deleted = 0
        """,
        "country_visits": """
            SELECT v.trip_country_id AS visit_id, v.trip_id, v.country_id AS id, v.country_id,
                   v.in_date AS `start`, v.out_date AS `end`, s.country_score AS score
            FROM trip_country_list v JOIN trip_list t ON t.trip_id = v.trip_id
            LEFT JOIN trip_country_score s ON s.trip_country_id = v.trip_country_id
            WHERE t.is_deleted = 0
        """,
        "city_visits": """
            SELECT v.trip_location_id AS visit_id, v.trip_id, v.location_id AS id, v.country_id,
                   v.location_in AS `start`, v.location_out AS `end`, s.location_score AS score,
                   v.memo, EXISTS(SELECT 1 FROM trip_location_url u
                                   WHERE u.trip_location_id = v.trip_location_id) AS has_link
            FROM trip_location_list v JOIN trip_list t ON t.trip_id = v.trip_id
            LEFT JOIN trip_location_score s ON s.trip_location_id = v.trip_location_id
            WHERE t.is_deleted = 0
        """,
    }
    result = {}
    for key, sql in queries.items():
        cursor.execute(sql)
        result[key] = list(cursor.fetchall())
    return result


def open_ended(row):
    # Temporary policy until 018 introduces explicit trip types.
    return row.get("end") == date.max


def valid_range(row):
    start, end = row.get("start"), row.get("end")
    return start is not None and end is not None and start <= end


def overlap_year(row, year):
    return valid_range(row) and row["start"].year <= year <= row["end"].year


def date_years(row):
    if not valid_range(row):
        return (row["start"].year,) if row.get("start") is not None else ()
    return range(row["start"].year, row["end"].year + 1)


def matches_year(row, year):
    return year is None or year in date_years(row)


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


def with_visit_timing(row, trip):
    """Separate observed visit years from bounds on the first arrival.

    The first-visit interval is exact with a recorded start, otherwise the
    possible start is bounded by the parent trip and the visit's recorded end.
    """
    row = dict(row)
    for key in ("start", "end"):
        if row[key] == date.max:
            row[key] = None
    if open_ended(trip):
        start, end = row["start"], row["end"]
        actual = start or end
        years = date_years(dict(start=actual, end=end))
        lower, upper = start or trip["start"], actual
        if lower and upper and lower > upper:
            lower = None
        return dict(row, years=years, first_bounds=(lower, upper), inferred_year=False,
                    visit_date=actual, ordinary_period=None)
    if row["start"] is not None:
        lower = upper = row["start"]
        years = date_years(row)
        inferred = False
    else:
        lower = trip.get("start")
        trip_end = trip.get("end") if valid_range(trip) else None
        visit_end = row.get("end")
        upper = visit_end or trip_end
        if ((lower and upper and lower > upper) or
                (trip_end and visit_end and visit_end > trip_end)):
            # Contradictory dates cannot establish a reliable interval.
            lower = upper = None
        inferred = bool(lower and upper and lower.year == upper.year)
        years = (lower.year,) if inferred else ()
    begin = row["start"] or trip["start"]
    finish = row["end"] or trip["end"]
    return dict(row, years=years, first_bounds=(lower, upper), inferred_year=inferred,
                visit_date=row["start"], ordinary_period=(begin or finish, finish or begin))


def first_visit_groups(rows):
    """Find possible earliest visits globally, before applying detailed filters.

    A missing start can overlap another possible first visit. Count an inferred
    first year only if every possible earliest start falls in that same year.
    A filtered subset cannot claim an ambiguous earliest visit unless it
    includes all candidates. Exact ties share the earliest recorded date.
    """
    groups = defaultdict(list)
    for row in rows:
        groups[row["id"]].append(row)
    result = {}
    for ident, visits in groups.items():
        earliest_upper = min((r["first_bounds"][1] for r in visits
                              if r["first_bounds"][1] is not None), default=None)
        possible = [r for r in visits if earliest_upper is None or
                    r["first_bounds"][0] is None or r["first_bounds"][0] <= earliest_upper]
        first_years = {lo.year if lo and hi and lo.year == hi.year else None
                       for lo, hi in (r["first_bounds"] for r in possible)}
        first_year = next(iter(first_years)) if len(first_years) == 1 else None
        exact = all(lo is not None and lo == hi for lo, hi in
                    (r["first_bounds"] for r in possible))
        result[ident] = (first_year, {r["visit_id"] for r in possible}, exact)
    return result


def revisit_count(visits):
    """Count ordinary trips plus distinct open-ended dates outside their visits."""
    ordinary = {v["trip_id"] for v in visits if v["ordinary_period"] is not None}
    dates = {v["visit_date"] for v in visits if v["ordinary_period"] is None and v["visit_date"]}
    if not dates:
        return len(ordinary)
    periods = [v["ordinary_period"] for v in visits if v["ordinary_period"] is not None]
    return len(ordinary) + sum(not any(lo and lo <= d <= hi for lo, hi in periods) for d in dates)


def ranking(rows, master, sort):
    groups = defaultdict(list)
    for row in rows:
        groups[row["id"]].append(row)
    results = []
    for ident, visits in groups.items():
        item = master[ident]
        scores = [v["score"] for v in visits if v["score"] is not None]
        latest = max((v["visit_date"] for v in visits if v["visit_date"]), default=None)
        results.append(dict(id=ident, name=item["name"], count=len({v["trip_id"] for v in visits}),
                            revisit_events=revisit_count(visits),
                            avg=mean(scores), scores=len(scores), latest=latest,
                            unlimited=item["unlimited"] == "Y"))
    def key(item):
        score = item["avg"]
        latest = item["latest"].toordinal() if item["latest"] else 0
        if sort == "score":
            order = (score is None, -(score or 0), -item["scores"], -item["count"])
        elif sort == "latest":
            order = (-latest, -item["count"])
        else:
            order = (-item["count"], -latest)
        return (*order, item["name"].casefold(), item["id"])
    results.sort(key=key)
    # Unlimited is a master flag, not a finite ranking value.
    return {"finite": [r for r in results if not r["unlimited"]],
            "unlimited": [r for r in results if r["unlimited"]]}


def rating(rows, master):
    scores = [r["score"] for r in rows if r["score"] is not None]
    top = ranking(rows, master, "score")
    # Unlimited does not invalidate actual per-visit ratings.
    best = sorted((r for r in top["finite"] + top["unlimited"] if r["avg"] is not None),
                  key=lambda r: (-r["avg"], -r["scores"], r["name"].casefold(), r["id"]))
    counts = Counter(scores)
    return {"average": mean(scores), "rated": len(scores), "total": len(rows),
            "rate": percent(len(scores), len(rows)), "unrated": len(rows) - len(scores),
            "distribution": [{"label": str(n), "value": counts[n]} for n in range(1, 11)],
            "top": best[:5]}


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


def build_dashboard(data, filters):
    countries = {r["id"]: r for r in data["countries"]}
    cities = {r["id"]: r for r in data["cities"]}
    regions = {r["id"]: r["name"] for r in data["regions"]}
    year = filters.get("year")
    region = filters.get("region_id")
    status = filters.get("status")
    exclude_domestic = filters.get("exclude_domestic", False)
    calendar_only = filters.get("calendar_only", True)
    trip_ids = set(filters.get("trip_id", ()))
    country_ids = set(filters.get("country_id", ()))
    city_ids = set(filters.get("location_id", ()))
    domestic = {c["id"] for c in countries.values() if c["en"].strip().casefold() == "korea republic"}
    # Display the explicit scope rather than treating calendar visibility as a trip type.
    all_trips = {t["id"]: t for t in data["trips"] if not calendar_only or t["visible"] == "Y"}
    all_cv = [with_visit_timing(v, all_trips[v["trip_id"]]) for v in data["country_visits"]
              if v["trip_id"] in all_trips and v["id"] in countries]
    all_lv = [with_visit_timing(v, all_trips[v["trip_id"]]) for v in data["city_visits"]
              if v["trip_id"] in all_trips and v["id"] in cities and v["country_id"] in countries]
    indefinite = {i for i, t in all_trips.items() if open_ended(t)}
    year_options = {y for i, t in all_trips.items() if i not in indefinite for y in date_years(t)}
    year_options.update(y for v in all_cv + all_lv if v["trip_id"] in indefinite for y in v["years"])
    if year not in year_options:
        year = None
    global_first_country = first_visit_groups(all_cv)
    global_first_city = first_visit_groups(all_lv)

    def geographic(country_id):
        country = countries[country_id]
        return (not exclude_domestic or country_id not in domestic) and (
            region is None or (region == "unclassified" and country["region_id"] is None) or country["region_id"] == region
        ) and (not country_ids or country_id in country_ids)

    def category(item):
        return not status or item["status"] == status

    def selected_trip(trip_id):
        t = all_trips[trip_id]
        return (not trip_ids or trip_id in trip_ids) and (trip_id in indefinite or matches_year(t, year))

    candidate_ids = {t for t in all_trips if selected_trip(t)}

    # Restrict by destination before date evaluation so unresolved visit years
    # can be counted and disclosed even when a selected year excludes them.
    eligible_lv = [v for v in all_lv if v["trip_id"] in candidate_ids and geographic(v["country_id"]) and
                   category(cities[v["id"]]) and (not city_ids or v["id"] in city_ids)]
    eligible_parents = {(v["trip_id"], v["country_id"]) for v in eligible_lv}
    eligible_cv = [v for v in all_cv if v["trip_id"] in candidate_ids and geographic(v["country_id"]) and
                   category(countries[v["id"]]) and
                   (not city_ids or (v["trip_id"], v["country_id"]) in eligible_parents)]
    lv = [v for v in eligible_lv if year is None or year in v["years"]]
    city_parents = {(v["trip_id"], v["country_id"]) for v in lv}
    cv = [v for v in eligible_cv if (year is None or year in v["years"]) and
          (not city_ids or (v["trip_id"], v["country_id"]) in city_parents)]
    trip_destinations = defaultdict(set)
    for v in all_cv + all_lv:
        trip_destinations[v["trip_id"]].add(v["country_id"])
    if exclude_domestic:
        # A mixed or unclassified trip is not confirmed domestic-only.
        candidate_ids = {t for t in candidate_ids
                         if not trip_destinations[t] or not trip_destinations[t] <= domestic}
    if region is not None or country_ids or city_ids or status:
        candidate_ids &= {v["trip_id"] for v in cv + lv}
    trips = [all_trips[t] for t in sorted(candidate_ids - indefinite)]
    cv = [v for v in cv if v["trip_id"] in candidate_ids]
    lv = [v for v in lv if v["trip_id"] in candidate_ids]
    unresolved_years = {"country": sum(not v["years"] for v in eligible_cv),
                        "city": sum(not v["years"] for v in eligible_lv)}
    inferred_years = {"country": sum(v["inferred_year"] for v in cv),
                      "city": sum(v["inferred_year"] for v in lv)}

    # Master status describes the destination, not the purpose of a particular trip.
    # Undated wishlist is shown in master-only scope, never invented in a selected year/trip.
    historical_scope = year is not None or bool(trip_ids)
    observed_countries = {v["id"] for v in cv}
    observed_cities = {v["id"] for v in lv}
    master_cities = [c for c in cities.values() if
                     (c["id"] in observed_cities if historical_scope else
                      geographic(c["country_id"]) and category(c) and (not city_ids or c["id"] in city_ids))]
    # For city selection account for current master parent and recorded parent.
    selected_parents = {c["country_id"] for c in cities.values() if c["id"] in city_ids}
    selected_parents.update(v["country_id"] for v in all_lv if v["id"] in city_ids)
    parent_ids = selected_parents if city_ids else set()
    master_countries = [c for c in countries.values() if
                        (c["id"] in observed_countries if historical_scope else
                         geographic(c["id"]) and category(c) and (not city_ids or c["id"] in parent_ids))]
    status_counts = [{"label": label, "code": code,
                      "countries": sum(c["status"] == code for c in master_countries),
                      "cities": sum(c["status"] == code for c in master_cities)}
                     for code, label in STATUS_LABELS.items()]
    # The denominator is the registered master, not a hard-coded world total or status subset.
    region_rows = []
    for rid, name in list(regions.items()) + [(None, "미분류")]:
        registered = [c for c in countries.values() if c["region_id"] == rid and geographic(c["id"]) and
                      (not city_ids or c["id"] in parent_ids)]
        observed = sum(c["id"] in observed_countries for c in registered)
        # Union, not addition: a matching country is counted at most once.
        visited = (sum(c["id"] in observed_countries or
                       (c["status"] in ("TRIP", "STAY") and category(c)) for c in registered)
                   if not historical_scope else observed)
        wants = sum(c["status"] == "WANT" for c in master_countries if c["region_id"] == rid)
        want_cities = sum(c["status"] == "WANT" for c in master_cities if countries[c["country_id"]]["region_id"] == rid)
        if registered:
            region_rows.append(dict(name=name, total=len(registered), visited=visited, want=wants,
                                    want_cities=want_cities, percent=percent(visited, len(registered))))

    yearly = defaultdict(lambda: {"count": 0, "days": 0, "country_ids": set(), "city_ids": set(),
                                  "new_country_ids": set(), "new_city_ids": set()})
    months = Counter()
    durations = Counter()
    total_days = 0
    complete_count = 0
    for t in trips:
        start = t["start"]
        if start and (year is None or start.year == year):
            yearly[start.year]["count"] += 1
            months[start.month] += 1
        if valid_range(t):
            complete_count += 1
            d = duration(t)
            durations[DURATION_LABELS[0 if d == 0 else 1 if d <= 3 else 2 if d <= 7 else 3 if d <= 14 else 4]] += 1
            for y in date_years(t):
                if year is None or y == year:
                    added = days_in_year(t, y)
                    yearly[y]["days"] += added
                    total_days += added
    unresolved_first = {}
    for rows, firsts, prefix in [(cv, global_first_country, "country"), (lv, global_first_city, "city")]:
        selected_visits = defaultdict(set)
        for v in rows:
            selected_visits[v["id"]].add(v["visit_id"])
            for y in v["years"]:
                if year is None or year == y:
                    yearly[y][prefix + "_ids"].add(v["id"])
        unresolved = 0
        for ident, selected in selected_visits.items():
            first_year, possible, exact = firsts[ident]
            if first_year is None:
                if selected & possible:
                    unresolved += 1
            elif (year is None or year == first_year) and selected & possible:
                if exact or possible <= selected:
                    yearly[first_year]["new_" + prefix + "_ids"].add(ident)
                else:
                    unresolved += 1
        unresolved_first[prefix] = unresolved
    if year is not None:
        yearly[year]
    if yearly:
        for y in range(min(yearly), max(yearly) + 1):
            yearly[y]
    years = [{"year": y, "count": v["count"], "days": v["days"],
              "countries": len(v["country_ids"]), "cities": len(v["city_ids"]),
              "new_countries": len(v["new_country_ids"]), "new_cities": len(v["new_city_ids"])}
             for y, v in sorted(yearly.items())]
    streak = best_streak = 0
    for y in years:
        streak = streak + 1 if y["count"] else 0
        best_streak = max(best_streak, streak)
    country_rank = ranking(cv, countries, filters.get("sort", "count"))
    city_rank = ranking(lv, cities, filters.get("sort", "count"))
    for selected_master, rank in ((master_countries, country_rank), (master_cities, city_rank)):
        ranked_ids = {r["id"] for r in rank["unlimited"]}
        for item in selected_master:
            if item["unlimited"] == "Y" and item["id"] not in ranked_ids:
                rank["unlimited"].append(dict(id=item["id"], name=item["name"], count=0, avg=None,
                                              scores=0, latest=None, unlimited=True))
        rank["unlimited"].sort(key=lambda r: (-r["count"], r["name"].casefold(), r["id"]))
    def revisit(rank):
        finite = [r for r in rank["finite"] if r["revisit_events"]]
        repeated = sum(r["revisit_events"] >= 2 for r in finite)
        return {"count": repeated, "total": len(finite), "rate": percent(repeated, len(finite))}
    highlights, gap = highlight(trips, cv, lv)
    return dict(status_counts=status_counts, region_rows=region_rows, country_count=len(observed_countries),
                city_count=len(observed_cities), trip_count=len(trips), total_days=total_days,
                incomplete=len(trips) - complete_count, years=years, streak=best_streak,
                monthly=[{"label": f"{m}월", "value": months[m]} for m in range(1, 13)],
                durations=[{"label": label, "value": durations[label]} for label in DURATION_LABELS],
                rankings={"country": country_rank, "city": city_rank},
                ratings={"country": rating(cv, countries), "city": rating(lv, cities)},
                revisits={"country": revisit(country_rank), "city": revisit(city_rank)},
                highlights=highlights, gap=gap,
                completeness=[{"label": label, "count": n, "total": d, "rate": percent(n, d)}
                              for label, n, d in [
                                  ("도시 방문 메모", sum(bool((v.get("memo") or "").strip()) for v in lv), len(lv)),
                                  ("도시 방문 외부 링크", sum(bool(v.get("has_link")) for v in lv), len(lv)),
                                  ("국가 방문 평점", sum(v["score"] is not None for v in cv), len(cv)),
                                  ("도시 방문 평점", sum(v["score"] is not None for v in lv), len(lv))
                              ]],
                year_options=sorted(year_options, reverse=True), selected_year=year,
                has_open_visits=any(v["trip_id"] in indefinite for v in cv + lv),
                historical_scope=historical_scope, hidden_count=len(data["trips"]) - len(all_trips),
                selected_hidden_count=sum(t["id"] in trip_ids and t["id"] not in all_trips
                                          for t in data["trips"]),
                unknown_destination_count=sum(not trip_destinations[t] for t in candidate_ids - indefinite),
                unresolved_years=unresolved_years, inferred_years=inferred_years,
                unresolved_first=unresolved_first)
