"""Year-independent month/day projection; source dates remain unchanged."""
from calendar import monthrange
from datetime import date


def build_month(trips, countries, locations, month, filters=None):
    filters = filters or {}
    trip_ids = set(filters.get("trip_id", ()))
    country_ids = set(filters.get("country_id", ()))
    city_ids = set(filters.get("location_id", ()))
    days = {day: [] for day in range(1, monthrange(2000, month)[1] + 1)}
    incomplete = 0
    for trip in trips:
        if trip.get("calendar_visible_yn", "Y") != "Y":
            continue
        if trip_ids and trip["trip_id"] not in trip_ids:
            continue
        start, end = trip['in_date'], trip['out_date']
        if not start or not end or end < start:
            incomplete += 1
            continue
        trip_countries = [row for row in countries if row['trip_id'] == trip['trip_id']]
        trip_locations = [row for row in locations if row['trip_id'] == trip['trip_id']]
        if country_ids:
            trip_countries = [r for r in trip_countries if r["country_id"] in country_ids]
            trip_locations = [r for r in trip_locations if r["country_id"] in country_ids]
        if city_ids:
            trip_locations = [r for r in trip_locations if r["location_id"] in city_ids]
        for year in range(start.year, end.year + 1):
            for day in range(1, monthrange(year, month)[1] + 1):
                actual = date(year, month, day)
                if not start <= actual <= end:
                    continue
                def matches(row, first, last):
                    return row[first] is not None and row[last] is not None and row[first] <= actual <= row[last]
                daily_countries = [r for r in trip_countries if matches(r, 'in_date', 'out_date')]
                daily_locations = [r for r in trip_locations if matches(r, 'location_in', 'location_out')]
                if city_ids:
                    if not daily_locations:
                        continue
                    parents = {r["country_id"] for r in daily_locations}
                    daily_countries = [r for r in daily_countries if r["country_id"] in parents]
                if country_ids and not (daily_countries or daily_locations):
                    continue
                days[day].append(dict(trip, actual_date=actual,
                                      countries=daily_countries, locations=daily_locations))
    for entries in days.values():
        entries.sort(key=lambda entry: (entry['actual_date'], entry['trip_id']), reverse=True)
    return days, incomplete
