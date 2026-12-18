from datetime import date

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for

from app.services import assignment_service, project_service, task_service
from app.utils import login_required

tasks_bp = Blueprint("tasks", __name__)


@tasks_bp.route("/tasks/")
@login_required
def list_view():
    f = {"project_id": request.args.get("project_id", type=int), "status": request.args.get("status", ""),
         "priority": request.args.get("priority", ""), "query": request.args.get("q", ""),
         "overdue_only": request.args.get("overdue") == "1"}
    return render_template("tasks/list.html", tasks=task_service.list_tasks(**f), f=f,
                           projects=project_service.list_projects("all", ""),
                           statuses=task_service.STATUSES, priorities=task_service.PRIORITIES)


@tasks_bp.route("/projects/<int:project_id>/tasks/new", methods=["GET", "POST"])
@login_required
def new(project_id):
    project = project_service.get(project_id)
    if project is None:
        abort(404)
    values, errors = {"priority": "Medium"}, {}
    if request.method == "POST":
        clean, validation_errors = task_service.validate(request.form)
        warning = task_service.schedule_warning(clean.get("start_date"), clean.get("due_date"))
        if warning and request.form.get("confirm_schedule") != "1":
            values, errors = clean, {"_": warning}
            new_id = None
        else:
            new_id, values, errors = task_service.create_task(project, request.form)
        if new_id:
            ids = request.form.getlist("employee_id", type=int)
            if ids:
                task = task_service.get(new_id)
                schedules, schedule_error = assignment_service.schedule_from_form(
                    request.form, task, ids)
                error = schedule_error or assignment_service.assign(
                    task, ids, request.form.get("reason"),
                    schedule_by_employee=schedules)
                flash(error or "Task and employee assignments added.", "danger" if error else "success")
            else:
                flash("Task added.", "success")
            return redirect(url_for("tasks.detail", task_id=new_id))
    return render_template("tasks/form.html", title="Add Task", project=project, values=values, errors=errors,
                           editing=False, priorities=task_service.PRIORITIES,
                           schedule_warning=warning if request.method == "POST" else None)


@tasks_bp.route("/tasks/<int:task_id>")
@login_required
def detail(task_id):
    task = task_service.get(task_id)
    if task is None:
        abort(404)
    return render_template("tasks/detail.html", task=task, due_dates=task_service.due_dates(task_id),
                           history=task_service.history(task_id), allowed=task_service.allowed_statuses(task),
                           can_change_due=task_service.can_change_due_date(task),
                           opens_on=task_service.due_date_change_opens_on(task),
                           a=assignment_service.panel(task))


@tasks_bp.route("/tasks/<int:task_id>/edit", methods=["GET", "POST"])
@login_required
def edit(task_id):
    task = task_service.get(task_id)
    if task is None:
        abort(404)
    values, errors = task, {}
    if request.method == "POST":
        values, errors = task_service.update_task(task, request.form)
        if not errors:
            flash("Task updated.", "success")
            return redirect(url_for("tasks.detail", task_id=task_id))
        values = {**task, **(values or {})}
    return render_template("tasks/form.html", title="Edit Task", project={"id": task["project_id"], "project_code": task["project_code"],
                           "name": task["project_name"]}, values=values, errors=errors, editing=True,
                           task=task, priorities=task_service.PRIORITIES)


@tasks_bp.route("/tasks/<int:task_id>/status", methods=["POST"])
@login_required
def change_status(task_id):
    if task_service.get(task_id) is None:
        abort(404)
    error = task_service.change_status(task_id, request.form.get("new_status"), request.form.get("reason"))
    flash(error or "Status updated.", "danger" if error else "success")
    return redirect(url_for("tasks.detail", task_id=task_id))


@tasks_bp.route("/tasks/<int:task_id>/due-date", methods=["POST"])
@login_required
def change_due_date(task_id):
    if task_service.get(task_id) is None:
        abort(404)
    error = task_service.change_due_date(task_id, request.form)
    flash(error or "Due date changed.", "danger" if error else "success")
    if not error:
        for line in assignment_service.due_date_warnings(task_service.get(task_id)):
            flash("Check the new dates - " + line, "warning")
    return redirect(url_for("tasks.detail", task_id=task_id))


@tasks_bp.route("/tasks/<int:task_id>/assign", methods=["POST"])
@login_required
def assign(task_id):
    task = task_service.get(task_id)
    if task is None:
        abort(404)
    ids = request.form.getlist("employee_id", type=int)
    schedules, schedule_error = assignment_service.schedule_from_form(request.form, task, ids)
    error = schedule_error or assignment_service.assign(
        task, ids, request.form.get("reason"), schedule_by_employee=schedules)
    flash(error or "Employees assigned.", "danger" if error else "success")
    return redirect(url_for("tasks.detail", task_id=task_id))


@tasks_bp.route("/tasks/<int:task_id>/hours/<int:employee_id>", methods=["POST"])
@login_required
def set_hours(task_id, employee_id):
    task = task_service.get(task_id)
    if task is None:
        abort(404)
    error = assignment_service.set_hours(task, employee_id, request.form.get("assigned_hours"))
    flash(error or "Hours updated.", "danger" if error else "success")
    return redirect(url_for("tasks.detail", task_id=task_id))


@tasks_bp.route("/tasks/recommendations")
@login_required
def recommendations():
    try:
        start, end = date.fromisoformat(request.args.get("start", "")), date.fromisoformat(request.args.get("end", ""))
    except ValueError:
        return jsonify(error="Enter valid dates."), 400
    if start > end:
        return jsonify(error="The end date cannot be before the start date."), 400
    rows = assignment_service.candidates(start, end)
    return jsonify(rows=[{
        "id": r["employee"]["id"], "name": r["employee"]["full_name"],
        "status": r["status"], "free_hours": r["left_hours"],
        "days": [{"date": d["date"].isoformat(),
                  "available_hours": 0 if d["record_full_off"] else d["remaining"] / 60,
                  "full_off": d["record_full_off"]} for d in r["days"]]
    } for r in rows])


@tasks_bp.route("/tasks/<int:task_id>/unassign/<int:employee_id>", methods=["POST"])
@login_required
def unassign(task_id, employee_id):
    task = task_service.get(task_id)
    if task is None:
        abort(404)
    error = assignment_service.remove(task, employee_id, request.form.get("reason"))
    flash(error or "Employee removed from the task.", "danger" if error else "success")
    return redirect(url_for("tasks.detail", task_id=task_id))
