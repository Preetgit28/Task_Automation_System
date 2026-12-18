"""Task rules: validation, status changes, due-date changes and automatic start. No SQL here."""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from app import clock
from app.repositories import holiday_repo, task_repo as repo
from app.repositories.connection import DuplicateError

PRIORITIES = ("SEV-3", "High", "Medium", "Low")
STATUSES = ("Not Started", "In Progress", "Blocked", "Completed")
TRANSITIONS = {
    "Not Started": ("In Progress", "Blocked", "Completed"),
    "In Progress": ("Blocked", "Completed"),
    "Blocked": ("In Progress", "Completed"),
    "Completed": ("In Progress",),  # Admin can reopen a completed task
}
CLOSED_MSG = "This project is closed. Reopen the project to make changes."


def _decorate(row):
    if row is None:
        return None
    row = dict(row)
    row["task_code"] = f"{row['project_code']}-T{row['task_number']:03d}"
    row["is_overdue"] = row["status"] != "Completed" and row["due_date"] < clock.today()
    return row


def _parse_date(raw):
    try:
        return date.fromisoformat((raw or "").strip())
    except ValueError:
        return None


def validate(form, locked_start=None, fixed_due=None):
    """Return (clean, errors). locked_start/fixed_due are used when editing an existing task."""
    title = (form.get("title") or "").strip()
    description = (form.get("description") or "").strip() or None
    priority = form.get("priority") or ""
    errors = {}

    if not title:
        errors["title"] = "Task title is required."
    elif len(title) > 200:
        errors["title"] = "Task title must be 200 characters or fewer."
    if priority not in PRIORITIES:
        errors["priority"] = "Select a priority."

    start = locked_start if locked_start else _parse_date(form.get("start_date"))
    if start is None:
        errors["start_date"] = "Enter a valid start date."
    due = fixed_due if fixed_due else _parse_date(form.get("due_date"))
    if due is None:
        errors["due_date"] = "Enter a valid due date."
    if start and due and start > due:
        errors["start_date" if not locked_start else "due_date"] = "The start date cannot be later than the due date."

    hours, raw = None, (form.get("estimated_hours") or "").strip()
    if raw:
        try:
            hours = Decimal(raw)
            if hours <= 0 or hours > Decimal("9999.99") or hours.as_tuple().exponent < -2:
                raise InvalidOperation
        except InvalidOperation:
            errors["estimated_hours"] = "Enter a positive number with up to 2 decimals."

    return {"title": title, "description": description, "priority": priority,
            "start_date": start, "due_date": due, "estimated_hours": hours}, errors


def create_task(project, form):
    clean, errors = validate(form)
    if project["status"] == "Closed":
        errors["_"] = CLOSED_MSG
    if errors:
        return None, clean, errors
    clean["project_id"] = project["id"]
    try:
        task_id = repo.create_task(clean)
        apply_auto_status()
        return task_id, clean, {}
    except DuplicateError:
        return None, clean, {"_": "Could not number the task. Please try again."}


def schedule_warning(start, due):
    """Warn only when the start or end date itself is a non-working date."""
    if not start or not due:
        return None
    holidays = holiday_repo.dates_between(start, due)
    if start == due:
        if start.weekday() >= 5 or start in holidays:
            return f"Start and end date is a non-working date: {start.strftime('%d/%m/%Y')}."
        return None
    labels = []
    for label, day in (("Start date", start), ("End date", due)):
        if day.weekday() >= 5 or day in holidays:
            labels.append(f"{label} is a non-working date: {day.strftime('%d/%m/%Y')}")
    if not labels:
        return None
    return " ".join(labels) + "."


def update_task(task, form):
    if task["project_status"] == "Closed":
        return None, {"_": CLOSED_MSG}
    start_locked = task["start_date"] if task["status"] != "Not Started" else None
    clean, errors = validate(form, locked_start=start_locked, fixed_due=task["due_date"])
    if errors:
        return clean, errors
    repo.update_task(task["id"], clean)
    return clean, {}


def allowed_statuses(task):
    if task["project_status"] == "Closed":
        return ()
    return TRANSITIONS[task["status"]]


def change_status(task_id, new_status, reason):
    """Return an error message, or None when the change was saved."""
    task = get(task_id)
    reason = (reason or "").strip() or None
    if task["project_status"] == "Closed":
        return CLOSED_MSG
    if new_status not in allowed_statuses(task):
        return "That status change is not allowed."
    if new_status == "Blocked" and not reason:
        return "A reason is required when a task is Blocked."
    if reason and len(reason) > 500:
        return "The reason must be 500 characters or fewer."
    repo.change_status(task_id, task["status"], new_status, reason, "Admin")
    return None


def due_date_change_opens_on(task):
    """The due date can be changed from one day before it, and at any time after it."""
    return task["due_date"] - timedelta(days=1)


def can_change_due_date(task):
    return (task["status"] != "Completed" and task["project_status"] != "Closed"
            and clock.today() >= due_date_change_opens_on(task))


def change_due_date(task_id, form):
    """Return an error message, or None when the new due date was saved."""
    task = get(task_id)
    if task["project_status"] == "Closed":
        return CLOSED_MSG
    if task["status"] == "Completed":
        return "A completed task's due date cannot be changed."
    if not can_change_due_date(task):
        return "The due date can be changed from " + due_date_change_opens_on(task).strftime("%d/%m/%Y") + "."
    new_due = _parse_date(form.get("new_due_date"))
    reason = (form.get("reason") or "").strip()
    if new_due is None:
        return "Enter a valid new due date."
    if not reason:
        return "A reason is required to change the due date."
    if len(reason) > 500:
        return "The reason must be 500 characters or fewer."
    if new_due == task["due_date"]:
        return "The new due date is the same as the current one."
    if new_due < task["start_date"]:
        return "The new due date cannot be before the start date."
    if new_due < clock.today():
        return "The new due date cannot be in the past."
    repo.change_due_date(task_id, new_due, reason)
    return None


def apply_auto_status():
    """Not Started tasks whose start date has arrived become In Progress. Safe to run repeatedly."""
    return repo.auto_start(clock.today())


def list_tasks(project_id=None, status=None, priority=None, query="", overdue_only=False):
    rows = repo.list_tasks(project_id, status if status in STATUSES else None,
                           priority if priority in PRIORITIES else None, (query or "").strip())
    rows = [_decorate(r) for r in rows]
    return [r for r in rows if r["is_overdue"]] if overdue_only else rows


def get(task_id):
    return _decorate(repo.get(task_id))


def due_dates(task_id):
    return repo.due_dates(task_id)


def history(task_id):
    return repo.history(task_id)


def dashboard():
    counts = repo.status_counts()
    return {"counts": {s: counts.get(s, 0) for s in STATUSES}, "overdue": repo.overdue_count(clock.today())}
