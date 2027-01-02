from datetime import datetime


def parse_date(value):
    if not value:
        return None

    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def parse_optional_date(value):
    value = value.strip()
    if not value:
        return None, True

    parsed = parse_date(value)
    return parsed, parsed is not None


def outside_country_period(start, end, arrival, departure):
    from purpose_018 import safe_date
    start, end = safe_date(start), safe_date(end)
    return any((start is not None and day < start) or (end is not None and day > end)
               for day in (arrival, departure) if safe_date(day) is not None)


def visit_period_conflicts(start, end, existing_start, existing_end):
    # Missing dates are unknown, not open-ended intervals.
    if None in (start, end, existing_start, existing_end):
        return False
    if start == existing_start and end == existing_end:
        return True
    # A day visit at either endpoint is allowed; a day visit inside conflicts.
    return start < existing_end and existing_start < end


def calculate_stayed_day(in_date, out_date):
    if in_date is None or out_date is None:
        return None

    return (out_date - in_date).days
