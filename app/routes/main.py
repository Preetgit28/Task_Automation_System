from datetime import timedelta

from flask import Blueprint, render_template

from app import clock
from app.services import employee_service, project_service, task_service
from app.utils import login_required

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
@login_required
def home():
    employees = employee_service.list_employees("all", "")
    active = sum(1 for e in employees if e["is_active"])
    tasks = task_service.list_tasks()
    open_tasks = [t for t in tasks if t["project_status"] == "Active" and t["status"] != "Completed"]
    today = clock.today()
    due_soon = [t for t in open_tasks if today <= t["due_date"] <= today + timedelta(days=2)]
    blocked = [t for t in open_tasks if t["status"] == "Blocked"]
    overdue = [t for t in open_tasks if t["is_overdue"]]
    recent = sorted(open_tasks, key=lambda t: (t["due_date"], t["id"]))[:5]
    return render_template("home.html", total=len(employees), active=active,
                           inactive=len(employees) - active,
                           projects=len(project_service.list_projects("Active", "")),
                           dash=task_service.dashboard(), open_tasks=open_tasks,
                           due_soon=due_soon, blocked=blocked, overdue=overdue,
                           recent=recent, today=today)
