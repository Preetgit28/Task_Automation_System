"""Recommendation and assignment rules. No SQL here."""
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from app import clock
from app.repositories import assignment_repo as repo
from app.repositories.connection import DuplicateError
from app.services import availability_service, employee_service, task_service

LOOK_AHEAD_DAYS = availability_service.MAX_DAYS
HANDOVER_REASON = "Employee deactivated"


def check_window(task):
    """Dates to check. Future task: start to due. Started: today to due. Overdue: today only
    (the next working day if today is a weekend or holiday)."""
    today = clock.today()
    if task["due_date"] < today:
        return task["start_date"], today
    return max(task["start_date"], today), task["due_date"]


def lock_message(task):
    if task["project_status"] == "Closed":
        return task_service.CLOSED_MSG
    if task["status"] == "Completed":
        return "This task is completed. Reopen it to change who is assigned."
    return None


def _workload():
    counts = {}
    for row in repo.open_work():
        c = counts.setdefault(row["employee_id"], {"In Progress": 0, "Not Started": 0})
        if row["status"] in c:
            c[row["status"]] += 1
    return counts


def candidates(start, end):
    """Every active employee: Available first, then Partly available; lowest workload, then name."""
    counts = _workload()
    rows = availability_service.compute(start, end)
    for r in rows:
        c = counts.get(r["employee"]["id"], {})
        r["workload"], r["not_started"] = c.get("In Progress", 0), c.get("Not Started", 0)
    order = {"Available": 0, "Partly available": 1, "Unavailable": 2, "No working days": 3}
    rows.sort(key=lambda r: (order[r["status"]], -r["left_hours"],
                             r["workload"], r["employee"]["full_name"].lower()))
    return rows


def next_free_date(start):
    """First working day from start on which at least one active employee has no full day off."""
    rows = availability_service.compute(start, start + timedelta(days=LOOK_AHEAD_DAYS))
    free = [d["date"] for r in rows for d in r["days"] if not d["full_off"]]
    return min(free, default=None)


def movable(task, rows):
    """For a SEV-3 task: people working on lower-priority tasks. A suggestion only."""
    lower = {}
    for w in repo.open_work():
        if w["priority"] != "SEV-3" and w["task_id"] != task["id"]:
            code = f"{w['project_code']}-T{w['task_number']:03d}"
            lower.setdefault(w["employee_id"], []).append({**w, "task_code": code})
    return [{**r, "tasks": lower[r["employee"]["id"]]} for r in rows
            if r["employee"]["id"] in lower and r["status"] == "Partly available"]


def panel(task):
    """Everything the task page needs."""
    history = repo.for_task(task["id"])
    schedules = repo.schedule_for_task(task["id"])
    current = [a for a in history if a["removed_on"] is None]
    data = {"history": history, "locked": lock_message(task), "assigned": current, "others": [],
            "start": None, "end": None, "warning": None, "movable": [], "suggested_id": None}
    if data["locked"]:
        return data
    start, end = check_window(task)
    rows = candidates(start, end)
    by_id = {r["employee"]["id"]: r for r in rows}
    assigned = []
    for a in current:
        schedule = schedules.get(a["employee_id"], {})
        assigned.append({**a, "check": by_id.get(a["employee_id"]),
                         "schedule": schedule,
                         "assigned_hours": sum(float(v) for v in schedule.values())
                         if schedule else a["assigned_hours"]})
    data.update(start=start, end=end, assigned=assigned)
    taken = {a["employee_id"] for a in current}
    data["others"] = [r for r in rows if r["employee"]["id"] not in taken]
    available = [r for r in rows if r["status"] == "Available"]
    if not current and available:
        data["suggested_id"] = available[0]["employee"]["id"]
    if rows and not available and rows[0]["status"] != "No working days":
        data["warning"] = {"next_free": next_free_date(start)}
        if task["priority"] == "SEV-3":
            data["movable"] = movable(task, rows)
    return data


def _clean_reason(reason):
    return (reason or "").strip() or None


def _hours(raw):
    try:
        value = Decimal((raw or "").strip())
        if value <= 0 or value > 8 or value.as_tuple().exponent < -2:
            raise InvalidOperation
        return value
    except (InvalidOperation, AttributeError):
        return None


def _schedule_hours(raw):
    try:
        value = Decimal((raw or "").strip())
        if value < 0 or value > 8 or value.as_tuple().exponent < -2:
            raise InvalidOperation
        return value
    except (InvalidOperation, AttributeError):
        return None


def hours_from_form(form, employee_ids):
    """Read full-day/custom hours from a task assignment form."""
    out = {}
    for employee_id in employee_ids:
        if form.get(f"full_day_{employee_id}") == "1":
            out[employee_id] = "8"
        else:
            out[employee_id] = form.get(f"hours_{employee_id}") or "8"
    return out


def schedule_for(task, employee_id):
    """Return working dates and currently available hours for one employee."""
    start, end = check_window(task)
    rows = availability_service.compute(start, end, exclude_task_id=task["id"])
    row = next((r for r in rows if r["employee"]["id"] == employee_id), None)
    if row is None:
        return []
    return [{"date": d["date"], "available_hours": 0 if d["record_full_off"] else d["remaining"] / 60,
             "full_off": d["record_full_off"]} for d in row["days"]]


def schedule_from_form(form, task, employee_ids):
    """Read per-date hours submitted by the schedule UI."""
    schedules = {}
    for employee_id in employee_ids:
        prefix = f"schedule_{employee_id}_"
        if not any(key.startswith(prefix) for key in form.keys()):
            return None, None
        schedule = {}
        for day in schedule_for(task, employee_id):
            raw = form.get(f"schedule_{employee_id}_{day['date'].isoformat()}")
            hours = _schedule_hours(raw)
            if hours is None:
                return None, "Enter hours from 0 to 8 for every working date."
            schedule[day["date"]] = hours
        if not schedule:
            return None, "No working dates are available for this task."
        schedules[employee_id] = schedule
    return schedules, None


def _limit_error(task, employee_ids, hours_by_employee, exclude_task_id=None):
    start, end = check_window(task)
    rows = {r["employee"]["id"]: r
            for r in availability_service.compute(start, end, exclude_task_id=exclude_task_id)}
    errors = []
    for employee_id in employee_ids:
        row = rows.get(employee_id)
        hours = float(hours_by_employee[employee_id])
        if row is None:
            continue
        dates = []
        for day in row["days"]:
            if not day["record_full_off"] and hours > day["remaining"] / 60:
                dates.append(day["date"].strftime("%d/%m/%Y"))
        if dates:
            errors.append(f"{row['employee']['full_name']}: {', '.join(dates)}")
    if not errors:
        return None
    return ("Hours exceed free hours on " + "; ".join(errors)
            + ". Extra work can be recorded as support or night duty.")


def _schedule_limit_error(task, schedule_by_employee):
    start, end = check_window(task)
    rows = {r["employee"]["id"]: r
            for r in availability_service.compute(start, end, exclude_task_id=task["id"])}
    errors = []
    for employee_id, schedule in schedule_by_employee.items():
        row = rows.get(employee_id)
        if row is None:
            continue
        dates = []
        for day in row["days"]:
            hours = float(schedule.get(day["date"], 0))
            if not day["record_full_off"] and hours > day["remaining"] / 60:
                dates.append(day["date"].strftime("%d/%m/%Y"))
        if dates:
            errors.append(f"{row['employee']['full_name']}: {', '.join(dates)}")
    if not errors:
        return None
    return ("Hours exceed free hours on " + "; ".join(errors)
            + ". Extra work can be recorded as support or night duty.")


def assign(task, employee_ids, reason, hours_by_employee=None, schedule_by_employee=None):
    """Return an error message, or None when saved."""
    reason = _clean_reason(reason)
    ids = list(dict.fromkeys(employee_ids))
    if lock_message(task):
        return lock_message(task)
    if not ids:
        return "Select at least one employee."
    if reason and len(reason) > 500:
        return "The reason must be 500 characters or fewer."
    hours_by_employee = hours_by_employee or {}
    schedule_by_employee = schedule_by_employee or {}
    if not schedule_by_employee:
        for i in ids:
            raw = hours_by_employee.get(i, "8")
            hours = _hours(raw)
            if hours is None:
                return "Enter hours from 0.01 to 8, with no more than 2 decimals."
            hours_by_employee[i] = hours
    for i in ids:
        employee = employee_service.get(i)
        if employee is None or not employee["is_active"]:
            return "Only active employees can be assigned."
    if {a["employee_id"] for a in repo.for_task(task["id"]) if a["removed_on"] is None} & set(ids):
        return "That employee is already assigned to this task."
    error = (_schedule_limit_error(task, schedule_by_employee)
             if schedule_by_employee else _limit_error(task, ids, hours_by_employee))
    if error:
        return error
    try:
        repo.add(task["id"], ids, reason,
                 {i: hours_by_employee[i] for i in ids if i in hours_by_employee},
                 schedule_by_employee)
    except DuplicateError:
        return "That employee is already assigned to this task."
    return None


def remove(task, employee_id, reason):
    reason = _clean_reason(reason)
    if lock_message(task):
        return lock_message(task)
    if not reason:
        return "A reason is required to remove an employee."
    if len(reason) > 500:
        return "The reason must be 500 characters or fewer."
    if not any(a["employee_id"] == employee_id and a["removed_on"] is None for a in repo.for_task(task["id"])):
        return "That employee is not assigned to this task."
    repo.remove(task["id"], employee_id, reason)
    return None


def set_hours(task, employee_id, raw):
    """Edit hours for a current assignment; existing null hours are entered here."""
    if lock_message(task):
        return lock_message(task)
    hours = _hours(raw)
    if hours is None:
        return "Enter hours from 0.01 to 8, with no more than 2 decimals."
    if not any(a["employee_id"] == employee_id and a["removed_on"] is None
               for a in repo.for_task(task["id"])):
        return "That employee is not assigned to this task."
    existing = repo.schedule_for_task(task["id"]).get(employee_id)
    if existing:
        schedule = {day: hours for day in existing}
        error = _schedule_limit_error(task, {employee_id: schedule})
        if error:
            return error
        repo.set_schedule(task["id"], employee_id, schedule)
        return None
    error = _limit_error(task, [employee_id], {employee_id: hours}, exclude_task_id=task["id"])
    if error:
        return error
    repo.set_hours(task["id"], employee_id, hours)
    return None


def due_date_warnings(task):
    """After a due-date change: assigned employees who are not fully free in the new dates."""
    out = []
    for a in panel(task)["assigned"]:
        check = a.get("check")
        if check and (check["record_full_off_dates"] or check["record_lost_hours"]):
            days = ", ".join(d.strftime("%d/%m/%Y") for d in check["record_full_off_dates"])
            out.append(f"{a['full_name']}: {check['record_lost_hours']:g} hours lost"
                       + (f", full day off on {days}" if days else ""))
        if check:
            over = [d["date"].strftime("%d/%m/%Y") for d in check["days"]
                    if d["overbooked_hours"] > 0]
            if over:
                out.append(f"{a['full_name']}: over 8 hours on {', '.join(over)}")
    return out


def unfinished_for(employee_id):
    return [{**w, "task_code": f"{w['project_code']}-T{w['task_number']:03d}"}
            for w in repo.open_work() if w["employee_id"] == employee_id]


def handover_options(employee_id):
    """Each unfinished task with the active employees who could take it over."""
    out = []
    for w in unfinished_for(employee_id):
        start, end = check_window(w)
        rows = [r for r in candidates(start, end) if r["employee"]["id"] != employee_id]
        out.append({**w, "start": start, "end": end, "candidates": rows})
    return out


def deactivate_with_handover(employee_id, form):
    """Deactivate, moving only the tasks for which Admin chose a replacement. Returns an error or None."""
    moves = []
    for w in unfinished_for(employee_id):
        raw = form.get(f"replace_{w['task_id']}") or ""
        if not raw:
            continue  # Admin chose to leave it; the task page shows that this person is inactive
        new = employee_service.get(int(raw)) if raw.isdigit() else None
        if new is None or not new["is_active"] or new["id"] == employee_id:
            return "Choose an active employee as the replacement."
        already = any(a["employee_id"] == new["id"] and a["removed_on"] is None for a in repo.for_task(w["task_id"]))
        moves.append((w["task_id"], new["id"], already))
    repo.handover(employee_id, moves, HANDOVER_REASON)
    return None
