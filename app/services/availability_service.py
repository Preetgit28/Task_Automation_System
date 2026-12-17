"""Availability for a date range, built from the records and the pure calculation."""
from datetime import date, timedelta

from app.repositories import holiday_repo, record_repo as repo
from app.services import availability_calc as calc, employee_service

MAX_DAYS = 92


def parse_range(start_raw, end_raw, default):
    if not start_raw and not end_raw:
        return default, default, None
    try:
        start, end = date.fromisoformat(start_raw or ""), date.fromisoformat(end_raw or start_raw)
    except ValueError:
        return default, default, "Enter valid dates."
    if end < start:
        return start, end, "The end date cannot be before the start date."
    if (end - start).days + 1 > MAX_DAYS:
        return start, end, f"Choose a range of {MAX_DAYS} days or fewer."
    return start, end, None


def _group(rows, date_key, make):
    out = {}
    for r in rows:
        out.setdefault((r["employee_id"], r[date_key]), []).append(make(r))
    return out


def compute(start, end):
    holidays = holiday_repo.dates_between(start, end)
    sources = [_group(repo.leaves_between(start, end), "leave_date", calc.leave_item),
               _group(repo.comp_offs_between(start, end), "taken_on", calc.comp_off_item),
               _group(repo.supports_between(start, end), "duty_date", calc.support_item),
               _group(repo.rests_between(start, end), "rest_date", calc.rest_item)]
    results = []
    for e in employee_service.list_employees("active", ""):
        days, day = [], start
        while day <= end:
            if day.weekday() < 5 and day not in holidays:
                items = [i for src in sources for i in src.get((e["id"], day), [])]
                days.append({"date": day, **calc.day_result(items)})
            day += timedelta(days=1)
        off = [d["date"] for d in days if d["full_off"]]
        lost = sum(d["lost"] for d in days)
        if not days:
            status = "No working days"
        elif not off:
            status = "Available"
        elif len(off) == len(days):
            status = "Unavailable"
        else:
            status = "Partly available"
        results.append({"employee": e, "working_days": len(days), "full_off_dates": off, "lost_hours": lost / 60,
                        "left_hours": (len(days) * calc.OFFICE_MINUTES - lost) / 60, "status": status, "days": days})
    order = {"Available": 0, "Partly available": 1, "Unavailable": 2, "No working days": 3}
    return sorted(results, key=lambda r: (order[r["status"]], r["employee"]["full_name"]))
