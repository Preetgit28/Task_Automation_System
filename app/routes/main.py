from flask import Blueprint, render_template

from app.services import employee_service, project_service, task_service
from app.utils import login_required

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
@login_required
def home():
    employees = employee_service.list_employees("all", "")
    active = sum(1 for e in employees if e["is_active"])
    return render_template("home.html", total=len(employees), active=active, inactive=len(employees) - active,
                           projects=len(project_service.list_projects("Active", "")), dash=task_service.dashboard())
