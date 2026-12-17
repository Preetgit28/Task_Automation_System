"""Recommendation and assignment rules. No SQL here."""
from datetime import timedelta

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
        days = availability_service.compute(today, today + timedelta(days=14))
        working = [d["date"] for r in days for d in r["days"]]
        day = min(working, default=today)
        return day, day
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
    rows.sort(key=lambda r: (order[r["status"]], r["workload"], r["employee"]["full_name"].lower()))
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
    current = [a for a in history if a["removed_on"] is None]
    data = {"history": history, "locked": lock_message(task), "assigned": current, "others": [],
            "start": None, "end": None, "warning": None, "movable": [], "suggested_id": None}
    if data["locked"]:
        return data
    start, end = check_window(task)
    rows = candidates(start, end)
    by_id = {r["employee"]["id"]: r for r in rows}
    data.update(start=start, end=end, assigned=[{**a, "check": by_id.get(a["employee_id"])} for a in current])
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


def assign(task, employee_ids, reason):
    """Return an error message, or None when saved."""
    reason = _clean_reason(reason)
    ids = list(dict.fromkeys(employee_ids))
    if lock_message(task):
        return lock_message(task)
    if not ids:
        return "Select at least one employee."
    if reason and len(reason) > 500:
        return "The reason must be 500 characters or fewer."
    for i in ids:
        employee = employee_service.get(i)
        if employee is None or not employee["is_active"]:
            return "Only active employees can be assigned."
    if {a["employee_id"] for a in repo.for_task(task["id"]) if a["removed_on"] is None} & set(ids):
        return "That employee is already assigned to this task."
    try:
        repo.add(task["id"], ids, reason)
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


def due_date_warnings(task):
    """After a due-date change: assigned employees who are not fully free in the new dates."""
    out = []
    for a in panel(task)["assigned"]:
        check = a.get("check")
        if check and (check["full_off_dates"] or check["lost_hours"]):
            days = ", ".join(d.strftime("%d/%m/%Y") for d in check["full_off_dates"])
            out.append(f"{a['full_name']}: {check['lost_hours']:g} hours lost" + (f", full day off on {days}" if days else ""))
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
