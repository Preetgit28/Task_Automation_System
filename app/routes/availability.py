from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for

from app import clock
from app.services import assignment_service, availability_service as service, employee_service, task_service
from app.utils import login_required

availability_bp = Blueprint("availability", __name__, url_prefix="/availability")


def _range():
    default = service.next_working_day(clock.today())
    return service.parse_range(request.args.get("start"), request.args.get("end"), default)


@availability_bp.route("/")
@login_required
def index():
    start, end, error = _range()
    results = service.compute(start, end) if not error else []
    results.sort(key=lambda r: (-r["left_hours"], r["employee"]["full_name"].lower()))
    tasks = [t for t in task_service.list_tasks()
             if t["project_status"] == "Active"
             and t["status"] in ("Not Started", "In Progress")]
    return render_template("availability/index.html", start=start, end=end, error=error,
                           results=results, tasks=tasks)


@availability_bp.route("/assign", methods=["POST"])
@login_required
def assign():
    employee_id = request.form.get("employee_id", type=int)
    task_id = request.form.get("task_id", type=int)
    task = task_service.get(task_id) if task_id else None
    if (task is None or task["project_status"] != "Active"
            or task["status"] not in ("Not Started", "In Progress")):
        flash("Choose a valid active task.", "danger")
    else:
        schedules, schedule_error = assignment_service.schedule_from_form(
            request.form, task, [employee_id])
        error = schedule_error or assignment_service.assign(
            task, [employee_id], request.form.get("reason"),
            schedule_by_employee=schedules)
        flash(error or "Employee assigned to the task.", "danger" if error else "success")
    start, end = request.form.get("start"), request.form.get("end")
    return redirect(url_for("availability.index", start=start, end=end))


@availability_bp.route("/task-schedule/<int:task_id>/<int:employee_id>")
@login_required
def task_schedule(task_id, employee_id):
    task = task_service.get(task_id)
    if (task is None or task["project_status"] != "Active"
            or task["status"] not in ("Not Started", "In Progress")):
        abort(404)
    return jsonify(days=[{"date": d["date"].isoformat(),
                          "available_hours": d["available_hours"],
                          "full_off": d["full_off"]}
                         for d in assignment_service.schedule_for(task, employee_id)])


@availability_bp.route("/employee/<int:employee_id>")
@login_required
def detail(employee_id):
    employee = employee_service.get(employee_id)
    if employee is None:
        abort(404)
    start, end, error = _range()
    result = None
    if not error:
        result = next((r for r in service.compute(start, end) if r["employee"]["id"] == employee_id), None)
    return render_template("availability/detail.html", employee=employee, start=start, end=end, error=error, result=result)
