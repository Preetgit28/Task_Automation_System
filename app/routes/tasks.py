from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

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
        new_id, values, errors = task_service.create_task(project, request.form)
        if new_id:
            flash("Task added.", "success")
            return redirect(url_for("tasks.detail", task_id=new_id))
    return render_template("tasks/form.html", title="Add Task", project=project, values=values, errors=errors,
                           editing=False, priorities=task_service.PRIORITIES)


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
    error = assignment_service.assign(task, request.form.getlist("employee_id", type=int), request.form.get("reason"))
    flash(error or "Employees assigned.", "danger" if error else "success")
    return redirect(url_for("tasks.detail", task_id=task_id))


@tasks_bp.route("/tasks/<int:task_id>/unassign/<int:employee_id>", methods=["POST"])
@login_required
def unassign(task_id, employee_id):
    task = task_service.get(task_id)
    if task is None:
        abort(404)
    error = assignment_service.remove(task, employee_id, request.form.get("reason"))
    flash(error or "Employee removed from the task.", "danger" if error else "success")
    return redirect(url_for("tasks.detail", task_id=task_id))
