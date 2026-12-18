"""Generate and display application alerts. Alert generation is safe to repeat."""
from datetime import timedelta

from app import clock
from app.repositories import alert_repo as repo, project_repo, record_repo
from app.services import assignment_service, task_service


def _add(alert_type, dedupe_key, message, task_id=None, employee_id=None):
    repo.add(alert_type, dedupe_key, message, task_id, employee_id)


def _conflicts(today):
    end = today + timedelta(days=92)
    leaves = record_repo.leaves_between(today, end)
    supports = record_repo.supports_between(today, end)
    nights = record_repo.nights_between(today, end)
    duties = {(r["employee_id"], r["duty_date"]) for r in supports + nights}
    for leave in leaves:
        key = (leave["employee_id"], leave["leave_date"])
        if key in duties:
            _add("leave_duty_conflict", f"leave-duty:{leave['employee_id']}:{leave['leave_date']}",
                 f"Leave and duty conflict on {leave['leave_date'].strftime('%d/%m/%Y')}.",
                 employee_id=leave["employee_id"])


def generate():
    today = clock.today()
    tasks = task_service.list_tasks()
    for task in tasks:
        if task["project_status"] != "Active" or task["status"] == "Completed":
            continue
        code = task["task_code"]
        if task["due_date"] == today + timedelta(days=2):
            _add("due_soon", f"due-soon:{task['id']}:{today}",
                 f"{code} is due in 2 days.", task_id=task["id"])
        if task["due_date"] < today:
            _add("overdue", f"overdue:{task['id']}",
                 f"{code} is overdue.", task_id=task["id"])
        if task["status"] == "Blocked":
            _add("blocked", f"blocked:{task['id']}",
                 f"{code} is blocked.", task_id=task["id"])
        if task["priority"] == "SEV-3":
            _add("new_sev3", f"sev3:{task['id']}",
                 f"New SEV-3 task: {code}.", task_id=task["id"])
        panel = assignment_service.panel(task)
        if panel["warning"]:
            _add("no_one_free", f"no-free:{task['id']}:{today}",
                 f"No one is free for {code}.", task_id=task["id"])
        for warning in assignment_service.due_date_warnings(task):
            if "over 8 hours" in warning:
                _add("over_8", f"over-8:{task['id']}:{today}",
                     f"{code}: {warning}", task_id=task["id"])

    _conflicts(today)
    for row in record_repo.expiring_comp_offs(today, today + timedelta(days=3)):
        _add("comp_off_expiring",
             f"comp-expiry:{row['id']}",
             f"Comp-off expires on {row['expiry_date'].strftime('%d/%m/%Y')}.",
             employee_id=row["employee_id"])

    for project in project_repo.list_projects("Active", ""):
        tasks = task_service.list_tasks(project_id=project["id"])
        if tasks and all(t["status"] == "Completed" for t in tasks):
            _add("project_finished", f"project-finished:{project['id']}",
                 f"{project['project_code']} is finished. Mark it Completed or add a new task.",
                 task_id=tasks[0]["id"])


def unread():
    return repo.unread()


def unread_count():
    return repo.unread_count()


def mark_read(alert_id):
    repo.mark_read(alert_id)
