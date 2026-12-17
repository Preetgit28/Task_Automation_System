from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app.services import project_service, task_service
from app.utils import login_required

projects_bp = Blueprint("projects", __name__, url_prefix="/projects")


@projects_bp.route("/")
@login_required
def list_view():
    status = request.args.get("status", "Active")
    q = request.args.get("q", "")
    return render_template("projects/list.html", projects=project_service.list_projects(status, q), status=status, q=q)


@projects_bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    values, errors = {}, {}
    if request.method == "POST":
        new_id, values, errors = project_service.create(request.form)
        if new_id:
            flash("Project created. You can now add tasks.", "success")
            return redirect(url_for("projects.detail", project_id=new_id))
    return render_template("projects/form.html", title="Add Project", values=values, errors=errors)


@projects_bp.route("/<int:project_id>")
@login_required
def detail(project_id):
    project = project_service.get(project_id)
    if project is None:
        abort(404)
    return render_template("projects/detail.html", project=project,
                           tasks=task_service.list_tasks(project_id=project_id))


@projects_bp.route("/<int:project_id>/edit", methods=["GET", "POST"])
@login_required
def edit(project_id):
    project = project_service.get(project_id)
    if project is None:
        abort(404)
    values, errors = project, {}
    if request.method == "POST":
        values, errors = project_service.update(project_id, request.form)
        if not errors:
            flash("Project updated.", "success")
            return redirect(url_for("projects.detail", project_id=project_id))
    return render_template("projects/form.html", title="Edit Project", values=values, errors=errors)


@projects_bp.route("/<int:project_id>/status", methods=["POST"])
@login_required
def change_status(project_id):
    if project_service.get(project_id) is None:
        abort(404)
    close = request.form.get("action") == "close"
    project_service.set_closed(project_id, close)
    flash("Project closed." if close else "Project reopened.", "success")
    return redirect(url_for("projects.detail", project_id=project_id))
