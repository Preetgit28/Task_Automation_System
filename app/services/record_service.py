"""Availability records: validation, overlap warnings and rest scheduling. No SQL here."""
import calendar
from datetime import date, time, timedelta
from decimal import Decimal

from app import clock
from app.repositories import holiday_repo, record_repo as repo
from app.services import availability_calc as calc

KINDS = ("leave", "comp_off", "support", "night")
LEAVE_TYPES = ("Full Day", "First Half", "Second Half")


def _f(name, label, ftype="text", required=False, options=()):
    return {"name": name, "label": label, "type": ftype, "required": required, "options": options}


CONFIG = {
    "leave": {"title": "Leave", "fields": [_f("leave_date", "Leave Date", "date", True),
              _f("leave_type", "Leave Type", "select", True, LEAVE_TYPES), _f("reason", "Reason (optional)")]},
    "comp_off": {"title": "Comp-off", "fields": [
        _f("worked_date", "Date Worked (weekend or holiday)", "date", True),
        _f("duration", "Comp-off Earned", "select", True, ("Full Day", "Half Day")),
        _f("taken_on", "Day Taken (optional, same month)", "date"),
        _f("taken_part", "Part Taken (needed for a half day)", "select", False, ("", "First Half", "Second Half"))]},
    "support": {"title": "Support Duty", "fields": [_f("duty_date", "Duty Date", "date", True),
                _f("start_time", "Start Time", "time", True), _f("end_time", "End Time", "time", True),
                _f("notes", "Notes (optional)")]},
    "night": {"title": "Night Duty", "fields": [_f("duty_date", "Duty Start Date", "date", True),
              _f("start_time", "Start Time", "time", True), _f("end_time", "End Time (can be the next morning)", "time", True),
              _f("notes", "Notes (optional)")]},
}


def _date(raw):
    try:
        return date.fromisoformat((raw or "").strip())
    except ValueError:
        return None


def _time(raw):
    try:
        return time.fromisoformat((raw or "").strip())
    except ValueError:
        return None


def is_working_day(day, holidays=None):
    if holidays is None:
        holidays = holiday_repo.dates_between(day, day)
    return day.weekday() < 5 and day not in holidays


def month_end(day):
    return date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])


def _night_span(clean):
    s, e = calc.to_minutes(clean["start_time"]), calc.to_minutes(clean["end_time"])
    return s, (e if e > s else e + 1440)


def validate(kind, form):
    errors, clean = {}, {}
    text = lambda k: (form.get(k) or "").strip() or None

    if kind == "leave":
        d = _date(form.get("leave_date"))
        if d is None:
            errors["leave_date"] = "Enter a valid date."
        elif not is_working_day(d):
            errors["leave_date"] = "This date is a weekend or holiday, so no leave is needed."
        if form.get("leave_type") not in LEAVE_TYPES:
            errors["leave_type"] = "Select a leave type."
        clean = {"leave_date": d, "leave_type": form.get("leave_type"), "reason": text("reason")}
        if clean["reason"] and len(clean["reason"]) > 500:
            errors["reason"] = "Reason must be 500 characters or fewer."

    elif kind == "comp_off":
        w, taken = _date(form.get("worked_date")), _date(form.get("taken_on"))
        duration, part = form.get("duration"), (form.get("taken_part") or "").strip()
        if w is None:
            errors["worked_date"] = "Enter a valid date."
        elif is_working_day(w):
            errors["worked_date"] = "Comp-off is earned by working on a weekend or company holiday."
        if duration not in ("Full Day", "Half Day"):
            errors["duration"] = "Select Full Day or Half Day."
        expiry = month_end(w) if w else None
        if (form.get("taken_on") or "").strip():
            if taken is None:
                errors["taken_on"] = "Enter a valid date."
            elif w and not (w <= taken <= expiry):
                errors["taken_on"] = f"Comp-off must be taken within the same month (by {expiry:%d/%m/%Y})."
            elif not is_working_day(taken):
                errors["taken_on"] = "The day taken must be a working day."
            if "taken_on" not in errors:
                if duration == "Full Day":
                    part = "Full Day"
                elif part not in ("First Half", "Second Half"):
                    errors["taken_part"] = "Select First Half or Second Half."
        else:
            taken, part = None, None
        clean = {"worked_date": w, "duration": duration, "expiry_date": expiry, "taken_on": taken, "taken_part": part or None}

    elif kind == "support":
        d, s, e = _date(form.get("duty_date")), _time(form.get("start_time")), _time(form.get("end_time"))
        if d is None:
            errors["duty_date"] = "Enter a valid date."
        elif not is_working_day(d):
            errors["duty_date"] = "This date is a weekend or holiday. Record it as night duty or comp-off."
        if s is None:
            errors["start_time"] = "Enter a valid start time."
        if e is None:
            errors["end_time"] = "Enter a valid end time."
        if s and e:
            if calc.to_minutes(e) <= calc.to_minutes(s):
                errors["end_time"] = "End time must be after the start time on the same day. Use night duty for work past midnight."
            elif calc.overlap_minutes(((calc.to_minutes(s), calc.to_minutes(e)),), calc.OFFICE) == 0:
                errors["start_time"] = "This is outside office hours (10 AM to 7 PM). Record it as night duty."
        clean = {"duty_date": d, "start_time": s, "end_time": e, "notes": text("notes")}

    elif kind == "night":
        d, s, e = _date(form.get("duty_date")), _time(form.get("start_time")), _time(form.get("end_time"))
        if d is None:
            errors["duty_date"] = "Enter a valid date."
        if s is None:
            errors["start_time"] = "Enter a valid start time."
        if e is None:
            errors["end_time"] = "Enter a valid end time."
        clean = {"duty_date": d, "start_time": s, "end_time": e, "notes": text("notes"), "hours": None}
        if s and e:
            start, end = _night_span(clean)
            if calc.to_minutes(s) == calc.to_minutes(e):
                errors["end_time"] = "Start and end time cannot be the same."
            elif not ((start >= 1140 and end <= 1440 + 600) or end <= 600):
                errors["start_time"] = "Night duty must be outside office hours (7:00 PM to 10:00 AM)."
            else:
                clean["hours"] = (Decimal(end - start) / 60).quantize(Decimal("0.01"))
    if kind in ("support", "night") and clean.get("notes") and len(clean["notes"]) > 500:
        errors["notes"] = "Notes must be 500 characters or fewer."
    return clean, errors


# ---------- overlap warnings ----------
def _new_intervals(kind, clean):
    if kind == "leave":
        return {clean["leave_date"]: calc.PARTS[clean["leave_type"]]}
    if kind == "comp_off" and clean["taken_on"]:
        return {clean["taken_on"]: calc.PARTS[clean["taken_part"]]}
    if kind == "support":
        return {clean["duty_date"]: ((calc.to_minutes(clean["start_time"]), calc.to_minutes(clean["end_time"])),)}
    return {}


def _existing(employee_id, day, exclude):
    items = []
    for k, rows, make in (("leave", repo.leaves_between(day, day, employee_id), calc.leave_item),
                          ("comp_off", repo.comp_offs_between(day, day, employee_id), calc.comp_off_item),
                          ("support", repo.supports_between(day, day, employee_id), calc.support_item),
                          ("rest", repo.rests_between(day, day, employee_id), calc.rest_item)):
        items += [make(r) for r in rows if (k, r["id"]) != exclude]
    return items


def warnings(kind, employee_id, clean, exclude_id=None):
    out = []
    if kind == "night":
        start, end = _night_span(clean)
        for r in repo.nights_between(clean["duty_date"] - timedelta(days=1), clean["duty_date"] + timedelta(days=1), employee_id):
            if exclude_id and r["id"] == exclude_id:
                continue
            base = (r["duty_date"] - clean["duty_date"]).days * 1440
            s2, e2 = calc.to_minutes(r["start_time"]), calc.to_minutes(r["end_time"])
            e2 = e2 if e2 > s2 else e2 + 1440
            if max(start, base + s2) < min(end, base + e2):
                out.append(f"This overlaps with another night duty starting on {r['duty_date']:%d/%m/%Y}.")
        return out
    for day, ivs in _new_intervals(kind, clean).items():
        clash = [label for label, eivs in _existing(employee_id, day, (kind, exclude_id)) if calc.overlap_minutes(ivs, eivs) > 0]
        if clash:
            out.append(f"This overlaps with {', '.join(clash)} on {day:%d/%m/%Y}. The overlapping time is counted once.")
    return out


# ---------- rest scheduling ----------
def next_working(day, holidays):
    while day.weekday() >= 5 or day in holidays:
        day += timedelta(days=1)
    return day


def plan_rest(duty_date, hours):
    """Rest hour for hour, starting on the next working day. A day holds at most 8 hours; any remainder moves on."""
    holidays = holiday_repo.dates_between(duty_date, duty_date + timedelta(days=90))
    intended = duty_date + timedelta(days=1)
    day, remaining, out = next_working(intended, holidays), Decimal(hours), []
    while remaining > 0:
        take = min(remaining, Decimal(8))
        out.append({"rest_date": day, "rest_hours": take, "original_rest_date": intended, "is_full_day": take >= 8})
        remaining -= take
        day = next_working(day + timedelta(days=1), holidays)
    return out


# ---------- save / change ----------
def create(kind, employee_id, form, confirmed=False):
    """Return (record_id, clean, errors, warnings). With warnings and not confirmed, nothing is saved."""
    clean, errors = validate(kind, form)
    if errors:
        return None, clean, errors, []
    warn = warnings(kind, employee_id, clean)
    if warn and not confirmed:
        return None, clean, {}, warn
    if kind == "night":
        return repo.create_night(employee_id, clean, plan_rest(clean["duty_date"], clean["hours"])), clean, {}, []
    return repo.create(kind, employee_id, clean), clean, {}, []


def update(kind, record, form, confirmed=False):
    clean, errors = validate(kind, form)
    if errors:
        return False, clean, errors, []
    warn = warnings(kind, record["employee_id"], clean, record["id"])
    if warn and not confirmed:
        return False, clean, {}, warn
    if kind == "night":
        repo.update_night(record["id"], record["employee_id"], clean, plan_rest(clean["duty_date"], clean["hours"]))
    else:
        repo.update(kind, record["id"], clean)
    return True, clean, {}, []


def cancel(kind, record_id):
    repo.cancel(kind, record_id)


def get(kind, record_id):
    return repo.get(kind, record_id)


def comp_off_state(row):
    if row["status"] == "Cancelled":
        return "Cancelled"
    if row["taken_on"]:
        return "Taken"
    return "Expired" if clock.today() > row["expiry_date"] else "Unused"


def employee_records(employee_id):
    out = {}
    for kind in KINDS:
        rows = []
        for r in repo.list_for_employee(kind, employee_id):
            r = dict(r)
            r["state"] = comp_off_state(r) if kind == "comp_off" else r["status"]
            for t in ("start_time", "end_time"):
                if t in r:
                    r[t] = calc.fmt(calc.to_minutes(r[t]))
            rows.append(r)
        out[kind] = rows
    out["rests"] = repo.rests_for_employee(employee_id)
    return out


def form_values(row):
    v = dict(row)
    for t in ("start_time", "end_time"):
        if t in v and v[t] is not None and not isinstance(v[t], str):
            v[t] = calc.fmt(calc.to_minutes(v[t]))
    return v
